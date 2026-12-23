"""Konektor DHIS2 (BACA SAJA): menarik data agregat mingguan dari instansi DHIS2 lain dan memasukkannya lewat kontrak data baku.

SINYAL di sini hanya lapisan analisis: tidak menulis balik ke DHIS2, tidak menyimpan data individual, dan tidak menjadi data induk.

Pengaturan (variabel lingkungan, lihat .env.example; JANGAN disimpan di folder portabel yang dibagikan):
  DHIS2_URL     alamat dasar instansi, mis. https://dhis2.contoh.go.id  (HTTPS wajib, kecuali localhost atau DHIS2_IZINKAN_HTTP=1)
  DHIS2_TOKEN   token akses pribadi (personal access token) akun BACA-SAJA; dikirim lewat header, tidak pernah lewat URL atau log
  DHIS2_PEMETAAN  jalur berkas pemetaan JSON (bawaan: data/dhis2_pemetaan.json; contoh: data/dhis2_pemetaan.contoh.json)
  DHIS2_MINGGU_AWAL  jumlah minggu ke belakang saat pertama kali menarik (bawaan 26)
  DHIS2_ARSIP   1 = simpan respons mentah di arsip_publik/dhis2 (bawaan 0: data bukan publik, ikuti perjanjian data)

Yang diambil: GET /api/dataValueSets.json (per set data, unit organisasi akar + anak, potongan 13 minggu) dan, bila pemetaan
meminta, GET /api/organisationUnits.json?fields=id,code. Hanya kolom dataElement, period, orgUnit, categoryOptionCombo, dan
value yang dipakai; kolom lain (mis. storedBy, comment) dibuang agar tidak ada nama pengguna yang tersimpan.
Periode yang dipahami: mingguan ISO DHIS2 (mis. 2026W10). Jenis periode lain dilewati dan dihitung di detail tarikan.
Lisensi: data milik pengelola instansi DHIS2; penggunaan sesuai perjanjian data dengan pengelolanya.
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings

from ..models import Wilayah
from .dasar import GagalAmbil, Konektor
from .kontrak import AGREGASI, INDIKATOR, SUMBER_PER_LAPISAN, BarisKontrak, agregasikan, periksa_indikator, simpan

LISENSI_DHIS2 = ("Data milik pengelola instansi DHIS2; penggunaan sesuai perjanjian data dengan pengelolanya. "
                 "Bukan data publik; jangan dipublikasikan tanpa izin.")
PERIODE_MINGGU = re.compile(r"^(\d{4})W(\d{1,2})$")
POTONGAN_MINGGU = 13


class GalatPemetaan(ValueError):
    pass


def muat_pemetaan(jalur):
    """Baca dan periksa berkas pemetaan. Kesalahan dikumpulkan lalu dilaporkan sekaligus (GalatPemetaan)."""
    try:
        mentah = json.loads(Path(jalur).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GalatPemetaan(f"Berkas pemetaan tidak ditemukan: {jalur}") from None
    except json.JSONDecodeError as e:
        raise GalatPemetaan(f"Berkas pemetaan bukan JSON yang sah: {e}") from None
    salah = []
    if not isinstance(mentah, dict) or mentah.get("versi") != 1:
        salah.append('"versi" harus 1')
    data_set = mentah.get("data_set") or []
    if not isinstance(data_set, list) or not data_set or not all(isinstance(x, str) and x for x in data_set):
        salah.append('"data_set" wajib berisi daftar UID set data')
    if not (isinstance(mentah.get("unit_organisasi_akar"), str) and mentah["unit_organisasi_akar"]):
        salah.append('"unit_organisasi_akar" wajib berisi UID unit organisasi akar (mis. provinsi atau nasional)')
    unit = mentah.get("unit_organisasi") or {}
    if not isinstance(unit, dict) or any(not re.fullmatch(r"\d{4}", str(v)) for v in unit.values()):
        salah.append('"unit_organisasi" harus berupa {UID: kode Kemendagri 4 digit}')
    if not unit and not mentah.get("unit_dari_kode"):
        salah.append('isi "unit_organisasi" atau setel "unit_dari_kode": true (kode unit organisasi = kode Kemendagri)')
    indikator = mentah.get("indikator") or []
    if not isinstance(indikator, list) or not indikator:
        salah.append('"indikator" wajib berisi sedikitnya satu pemetaan')
    pemetaan = {}
    for i, p in enumerate(indikator if isinstance(indikator, list) else [], 1):
        if not isinstance(p, dict) or not p.get("data_element"):
            salah.append(f"indikator #{i}: 'data_element' wajib")
            continue
        salah += [f"indikator #{i}: {m}" for m in periksa_indikator(p.get("indikator"), p.get("spesies"))]
        if p.get("agregasi") and p["agregasi"] not in AGREGASI:
            salah.append(f"indikator #{i}: agregasi harus salah satu dari {', '.join(AGREGASI)}")
        pemetaan.setdefault(p["data_element"], []).append(p)
    if salah:
        raise GalatPemetaan("Pemetaan DHIS2 tidak sah:\n- " + "\n- ".join(salah))
    return {"data_set": data_set, "akar": mentah["unit_organisasi_akar"], "unit": {k: str(v) for k, v in unit.items()},
            "unit_dari_kode": bool(mentah.get("unit_dari_kode")), "pemetaan": pemetaan}


def periksa_alamat(url, izinkan_http=False):
    u = urlparse(url)
    if u.scheme == "https" and u.netloc:
        return
    lokal = u.hostname in ("localhost", "127.0.0.1", "::1")
    if u.scheme == "http" and u.netloc and (lokal or izinkan_http):
        return
    raise GalatPemetaan("DHIS2_URL harus https:// (http hanya untuk localhost atau bila DHIS2_IZINKAN_HTTP=1), "
                        "agar token tidak terkirim tanpa enkripsi.")


def ke_minggu(periode):
    m = PERIODE_MINGGU.match(periode or "")
    if not m:
        return None
    t, w = int(m.group(1)), int(m.group(2))
    try:
        date.fromisocalendar(t, w, 1)
    except ValueError:
        return None
    return t, w


class Dhis2(Konektor):
    kode = "dhis2"
    nama = "DHIS2 (sistem lain; baca saja, bukan data publik)"
    sumber_data = SUMBER_PER_LAPISAN["manusia"]
    tingkat = "kabupaten"
    resolusi = "mingguan (ISO, periode Weekly DHIS2)"
    url_info = "https://dhis2.org"
    lisensi = LISENSI_DHIS2

    def tarik(self, ambil):
        url = (getattr(settings, "DHIS2_URL", "") or "").strip().rstrip("/")
        token = getattr(settings, "DHIS2_TOKEN", "") or ""
        if not url or not token:
            self.detail["dilewati"] = "DHIS2_URL atau DHIS2_TOKEN belum diisi (isi pada .env bila dipakai)"
            return
        periksa_alamat(url, getattr(settings, "DHIS2_IZINKAN_HTTP", False))
        pm = muat_pemetaan(getattr(settings, "DHIS2_PEMETAAN", ""))
        ambil.sesi.headers["Authorization"] = f"ApiToken {token}"     # lewat header; tidak masuk URL, arsip, atau log
        arsip = bool(getattr(settings, "DHIS2_ARSIP", False))
        master = set(Wilayah.objects.values_list("kode", flat=True))

        unit = dict(pm["unit"])
        if pm["unit_dari_kode"]:
            isi, _ = ambil.ambil(f"{url}/api/organisationUnits.json", params={"fields": "id,code", "paging": "false"},
                                 timeout=120, arsipkan=arsip)
            for u in json.loads(isi).get("organisationUnits", []):
                if u.get("code") and u["id"] not in unit:
                    unit[u["id"]] = str(u["code"])

        akhir = date.today()
        awal = akhir - timedelta(weeks=int(getattr(settings, "DHIS2_MINGGU_AWAL", 26)))
        if self.sejak:
            awal = date.fromisocalendar(self.sejak[0], self.sejak[1], 1)
        baris, tanpa_unit, tanpa_master, periode_lain, nonnumerik, diluar_pemetaan = [], set(), set(), 0, 0, 0
        mulai = awal
        while mulai <= akhir:
            selesai = min(akhir, mulai + timedelta(weeks=POTONGAN_MINGGU) - timedelta(days=1))
            params = {"dataSet": pm["data_set"], "orgUnit": pm["akar"], "children": "true",
                      "startDate": mulai.isoformat(), "endDate": selesai.isoformat()}
            isi, _ = ambil.ambil(f"{url}/api/dataValueSets.json", params=params, timeout=180, arsipkan=arsip)
            for v in json.loads(isi).get("dataValues", []):
                peta = pm["pemetaan"].get(v.get("dataElement"))
                if not peta:
                    diluar_pemetaan += 1
                    continue
                mg = ke_minggu(v.get("period"))
                if mg is None:
                    periode_lain += 1
                    continue
                kode = unit.get(v.get("orgUnit"))
                if kode is None:
                    tanpa_unit.add(v.get("orgUnit"))
                    continue
                if kode not in master:
                    tanpa_master.add(kode)
                    continue
                try:
                    nilai = float(v.get("value"))
                except (TypeError, ValueError):
                    nonnumerik += 1
                    continue
                for p in peta:
                    if p.get("kategori") and p["kategori"] != v.get("categoryOptionCombo"):
                        continue
                    baris.append(BarisKontrak(kode, mg[0], mg[1], p["indikator"], nilai, p.get("spesies")))
            mulai = selesai + timedelta(days=1)

        agregasi = {p["indikator"]: p["agregasi"] for ps in pm["pemetaan"].values() for p in ps if p.get("agregasi")}
        baris = agregasikan(baris, agregasi)
        try:
            self.baris = simpan(self, baris, SUMBER_PER_LAPISAN)
        except ValueError as e:
            raise GagalAmbil(f"Nilai tidak sesuai kontrak: {e}") from None
        self.detail.update({"nilai_diterima": len(baris), "periode_selain_mingguan": periode_lain, "nilai_bukan_angka": nonnumerik,
                            "di_luar_pemetaan": diluar_pemetaan, "unit_tanpa_pemetaan": len(tanpa_unit),
                            "contoh_unit_tanpa_pemetaan": sorted(tanpa_unit)[:10], "kode_di_luar_master": sorted(tanpa_master)[:20],
                            "dari": awal.isoformat(), "sampai": akhir.isoformat()})
        if tanpa_unit:
            self.peringatan(f"{len(tanpa_unit)} unit organisasi DHIS2 tidak punya pemetaan ke kode Kemendagri (dilewati).")
        if tanpa_master:
            self.peringatan(f"{len(tanpa_master)} kode kab/kota tidak ada di master wilayah (dilewati): {sorted(tanpa_master)[:5]}")
        if periode_lain:
            self.peringatan(f"{periode_lain} nilai berperiode selain mingguan ISO (Weekly) dilewati.")
