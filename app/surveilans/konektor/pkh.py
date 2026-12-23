"""Sitrep bulanan Ditjen PKH (Kementan) dari iSIKHNAS — kejadian penyakit hewan per kab/kota per BULAN.

URL   : https://awr.ditjenpkh.pertanian.go.id/sitreps/{PENYAKIT}/{YYYYMM}.html (tersedia sejak Mei 2025)
Tabel : (1) provinsi | kab | kejadian | kasus | desa [| kecamatan] (urutan kolom berubah antar-bulan -> dibaca
            berdasarkan NAMA header), (2) spesies | kejadian | kasus (tingkat nasional).
Aturan:
- Hanya kejadian terkonfirmasi diagnosa definitif (DX) di iSIKHNAS (sesuai keterangan sumber).
- Tabel kosong = TIDAK ADA kasus terkonfirmasi bulan itu (dicatat sebagai periode berlaporan dengan 0 baris).
- Satu sel kab berisi >1 kab/kota (dipisah koma/titik koma/'dan'/'&'/'/'): setiap kab dianggap punya kejadian;
  jumlah TIDAK dibagi (kejadian/kasus/desa dikosongkan per kab, angka gabungan asli disimpan di catatan).
- Nama kab tanpa awalan 'Kota' diasumsikan Kabupaten (konvensi sitrep: kota ditulis 'Kota ...'); bila tidak ada
  kabupaten bernama itu di provinsi tsb, dicocokkan tanpa jenis. Nama yang tidak cocok -> daftar tidak_cocok
  (dapat dipetakan lewat Alias wilayah, lalu tarik ulang).
Lisensi: tidak dinyatakan di situs. Mohon izin tertulis Ditjen PKH sebelum publikasi.
"""
import re
from datetime import date
from html.parser import HTMLParser

from django.db import transaction

from ..format_bebas.wilayah import Pencocok, kode_provinsi
from ..models import AliasWilayah, KejadianHewanBulanan, PeriodeLaporan, SumberData, Wilayah
from .dasar import Konektor, TidakAda

URL_DASAR = "https://awr.ditjenpkh.pertanian.go.id/sitreps"
PENYAKIT = ["HPAI", "Rabies", "Anthraks", "PMK", "LSD", "SE", "Jembrana", "ASF", "CSF", "Brucellosis", "Surra"]
NAMA_PENYAKIT = {
    "HPAI": "Avian Influenza (HPAI)", "Rabies": "Rabies", "Anthraks": "Antraks", "PMK": "Penyakit Mulut dan Kuku",
    "LSD": "Lumpy Skin Disease", "SE": "Septicaemia Epizootica", "Jembrana": "Penyakit Jembrana",
    "ASF": "African Swine Fever", "CSF": "Classical Swine Fever", "Brucellosis": "Brucellosis",
    "Surra": "Surra (Trypanosomiasis)",
}
BULAN_AWAL = (2025, 5)
LISENSI_PKH = "Lisensi tidak dinyatakan; mohon izin tertulis Ditjen PKH Kementan sebelum publikasi."
PEMISAH_KAB = re.compile(r"\s*(?:,|;|/|&|\+|\bdan\b)\s*", re.I)  # baris baru di sel = bungkus teks, bukan pemisah


class _Tabel(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tabel, self._t, self._baris, self._sel, self._dalam = [], None, None, None, False

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._t = []
        elif tag == "tr" and self._t is not None:
            self._baris = []
        elif tag in ("td", "th") and self._baris is not None:
            self._sel = []
        elif tag == "br" and self._sel is not None:
            self._sel.append("\n")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._sel is not None:
            self._baris.append(re.sub(r"[ \t\r\f\v]+", " ", "".join(self._sel)).strip())
            self._sel = None
        elif tag == "tr" and self._baris is not None:
            self._t.append(self._baris)
            self._baris = None
        elif tag == "table" and self._t is not None:
            self.tabel.append(self._t)
            self._t = None

    def handle_data(self, data):
        if self._sel is not None:
            self._sel.append(data)


def _int(v):
    v = re.sub(r"[^\d]", "", v or "")
    return int(v) if v else None


def parse_sitrep(html):
    """-> {'wilayah': [{provinsi, kab, kejadian, kasus, desa, kecamatan}], 'spesies': [...], 'ada_tabel': bool}."""
    p = _Tabel()
    p.feed(html.decode("utf-8", "replace") if isinstance(html, bytes) else html)
    hasil = {"wilayah": [], "spesies": [], "ada_tabel": False}
    for t in p.tabel:
        if not t:
            continue
        head = [h.strip().lower() for h in t[0]]
        isi = [r for r in t[1:] if any(c.strip() for c in r)]
        if "kab" in head or "kabupaten" in head:
            hasil["ada_tabel"] = True
            ix = {h: i for i, h in enumerate(head)}
            ip = ix.get("prop", ix.get("provinsi"))
            ik = ix.get("kab", ix.get("kabupaten"))
            for r in isi:
                if len(r) < len(head):
                    continue
                hasil["wilayah"].append({
                    "provinsi": r[ip] if ip is not None else "", "kab": r[ik],
                    "kejadian": _int(r[ix["kejadian"]]) if "kejadian" in ix else None,
                    "kasus": _int(r[ix["kasus"]]) if "kasus" in ix else None,
                    "desa": _int(r[ix["desa"]]) if "desa" in ix else None,
                    "kecamatan": _int(r[ix["kecamatan"]]) if "kecamatan" in ix else None,
                })
        elif "spec" in head or "spesies" in head:
            ix = {h: i for i, h in enumerate(head)}
            isp = ix.get("spec", ix.get("spesies"))
            for r in isi:
                if len(r) < len(head):
                    continue
                hasil["spesies"].append({"spesies": r[isp],
                                         "kejadian": _int(r[ix["kejadian"]]) if "kejadian" in ix else None,
                                         "kasus": _int(r[ix["kasus"]]) if "kasus" in ix else None})
    return hasil


def pisah_kab(teks):
    teks = re.sub(r"\s+", " ", teks or "")
    bagian = [b.strip(" .") for b in PEMISAH_KAB.split(teks) if b and b.strip(" .")]
    return bagian or [teks]


def cocokkan_kab(pencocok, nama, provinsi):
    """Nama sitrep -> (kode|None, catatan)."""
    n = nama.strip()
    if re.match(r"(?i)^(kota|kab\.?|kabupaten)\b", n):
        h = pencocok.cocokkan(n, provinsi)
        return h["kode"], h["metode"] if h["kode"] else f"{h['metode']}; saran {h['saran'][:3]}"
    h = pencocok.cocokkan("Kabupaten " + n, provinsi)
    if h["kode"]:
        return h["kode"], "jenis Kabupaten diasumsikan (tanpa awalan 'Kota')"
    h2 = pencocok.cocokkan(n, provinsi)
    if h2["kode"]:
        return h2["kode"], h2["metode"]
    return None, f"{h2['metode']}; saran {(h2['saran'] or h['saran'])[:3]}"


def daftar_bulan(awal, akhir):
    t, b = awal
    while (t, b) <= akhir:
        yield t, b
        b += 1
        if b > 12:
            t, b = t + 1, 1


def minggu_bulan(tahun, bulan):
    """Semua minggu ISO yang beririsan dengan bulan tsb: [(tahun_iso, minggu_iso), ...]."""
    d = date(tahun, bulan, 1)
    akhir = date(tahun + (bulan == 12), bulan % 12 + 1, 1).toordinal() - 1
    o = d.toordinal() - d.weekday()
    hasil = []
    while o <= akhir:
        t, m, _ = date.fromordinal(o).isocalendar()
        hasil.append((t, m))
        o += 7
    return hasil


class SitrepPKH(Konektor):
    kode = "pkh_sitrep"
    nama = "Sitrep Ditjen PKH (iSIKHNAS) — penyakit hewan per kab/kota per bulan"
    sumber_data = "pkh_sitrep"
    tingkat = "kabupaten"
    resolusi = "bulanan"
    url_info = "https://awr.ditjenpkh.pertanian.go.id/sitreps/"
    lisensi = LISENSI_PKH

    def tarik(self, ambil):
        hari_ini = date.today()
        penyakit = self.opsi.get("penyakit") or PENYAKIT
        awal = BULAN_AWAL
        if self.sejak:
            d = date.fromisocalendar(self.sejak[0], self.sejak[1], 1)
            awal = max(BULAN_AWAL, (d.year, d.month))
        sumber = SumberData.objects.get(pk=self.sumber_data)
        alias = dict(AliasWilayah.objects.values_list("alias", "kode"))
        pencocok = Pencocok(alias=alias)
        master = set(Wilayah.objects.values_list("kode", flat=True))
        ringkas = {}
        for pyk in penyakit:
            n_bulan = n_kosong = 0
            for t, b in daftar_bulan(awal, (hari_ini.year, hari_ini.month)):
                url = f"{URL_DASAR}/{pyk}/{t}{b:02d}.html"
                # bulan > 3 bulan lalu dianggap final -> boleh pakai arsip; 3 bulan terakhir selalu diambil ulang
                lama = (hari_ini.year - t) * 12 + hari_ini.month - b > 3 and not self.opsi.get("paksa")
                try:
                    isi, arsip = ambil.ambil(url, timeout=60, pakai_cache=lama)
                except TidakAda:
                    continue  # belum terbit
                except Exception as e:
                    self.peringatan(f"{pyk} {t}-{b:02d}: {e}")
                    continue
                try:
                    data = parse_sitrep(isi)
                except Exception as e:
                    self.peringatan(f"{pyk} {t}-{b:02d}: gagal parse ({e})")
                    continue
                if not data["ada_tabel"]:
                    self.peringatan(f"{pyk} {t}-{b:02d}: tabel kab/kota tidak ditemukan (format berubah?)")
                    continue
                n_bulan += 1
                n_kosong += not data["wilayah"]
                self._simpan(sumber, pyk, t, b, data, url, arsip, ambil.tarikan, pencocok, master)
                self.periode(f"{t}-{b:02d}")
            ringkas[pyk] = {"bulan": n_bulan, "bulan_tanpa_kasus": n_kosong}
        self.detail["per_penyakit"] = ringkas

    @transaction.atomic
    def _simpan(self, sumber, pyk, t, b, data, url, arsip, tarikan, pencocok, master):
        KejadianHewanBulanan.objects.filter(sumber=sumber, penyakit=pyk, tahun=t, bulan=b, is_sintetis=False).delete()
        objek, tidak = [], []
        for r in data["wilayah"]:
            nama_kab = pisah_kab(r["kab"])
            bersama = len(nama_kab) > 1
            asli = f"{r['provinsi']} | {r['kab']}"
            angka = f"kejadian {r['kejadian']}, kasus {r['kasus']}, desa {r['desa']}"
            for nk in nama_kab:
                kode, cat = cocokkan_kab(pencocok, nk, r["provinsi"])
                if kode and kode not in master:
                    cat, kode = f"kode {kode} belum ada di master wilayah", None
                if not kode:
                    tidak.append({"provinsi": r["provinsi"], "kab": nk, "alasan": cat})
                    self.peringatan(f"{pyk} {t}-{b:02d}: '{nk}' ({r['provinsi']}) tidak cocok: {cat}")
                    continue
                objek.append(KejadianHewanBulanan(
                    sumber=sumber, wilayah_id=kode, tahun=t, bulan=b, penyakit=pyk,
                    kejadian=None if bersama else r["kejadian"], kasus=None if bersama else r["kasus"],
                    desa=None if bersama else r["desa"], bersama=bersama, teks_asli=asli[:300],
                    catatan=(f"Baris gabungan {len(nama_kab)} kab/kota ({angka}); jumlah tidak dapat dibagi. "
                             if bersama else "") + (cat if cat not in ("nama", "jenis Kabupaten diasumsikan (tanpa awalan 'Kota')") else
                                                    ("jenis Kab. diasumsikan" if cat.startswith("jenis") else "")),
                    tarikan=tarikan))
        KejadianHewanBulanan.objects.bulk_create(self.validasi(objek))
        PeriodeLaporan.objects.update_or_create(
            sumber=sumber, penyakit=pyk, tahun=t, bulan=b, minggu=None,
            defaults={"jumlah_baris": len(data["wilayah"]), "tidak_cocok": tidak,
                      "ringkasan": {"spesies": data["spesies"], "kab_cocok": len(objek)},
                      "url": url, "sha256": arsip.sha256 if arsip else "", "tarikan": tarikan})
        self.baris += len(objek)
