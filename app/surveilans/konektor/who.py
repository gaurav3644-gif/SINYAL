"""WHO FluMart (FluID & FluNet), tingkat NASIONAL Indonesia, mingguan ISO.

FluID  : VIW_FID_EPI  -> ILI_CASE, ILI_OUTPATIENTS, SARI_CASE, SARI_INPATIENTS, SARI_DEATHS, jumlah situs.
FluNet : VIW_FNT      -> spesimen diperiksa, influenza positif (A/B, subtipe termasuk H5), RSV.

Penjumlahan kelompok umur FluID (hindari hitung ganda):
  1. Bila ada baris AGEGROUP 'All'/'ALL' bernilai -> pakai itu (total resmi).
  2. Bila tidak ada -> jumlahkan kelompok umur yang TIDAK tumpang tindih:
     0TO0 + 1TO4 + 5TO14 + UNKNOWN + skema dewasa {15TO49, 50TO64, 65TO} ATAU {15TO59, 60TO}
     (satu skema saja; bila keduanya terisi untuk indikator yang sama, pakai skema rinci dan beri catatan).
  3. Jumlah situs tidak dijumlahkan antar-umur (hanya dari baris All; bila tidak ada, nilai maksimum).
Selisih antara 'All' dan jumlah umur dicatat di kolom catatan (yang dipakai tetap 'All').
FluNet: baris per ORIGIN_SOURCE (SENTINEL / NONSENTINEL / NOTDEFINED) dijumlahkan per minggu.

Lisensi/atribusi: data WHO FluNet/FluID, "Source: WHO FluNet/FluID, www.who.int/tools/flunet"; penggunaan
mengikuti ketentuan WHO (atribusi wajib, bukan endorsement WHO).
"""
import csv
import io
from collections import defaultdict

from ..models import SeriKonteks, SumberData
from .dasar import Konektor

URL_FID = "https://xmart-api-public.who.int/FLUMART/VIW_FID_EPI"
URL_FNT = "https://xmart-api-public.who.int/FLUMART/VIW_FNT"
PARAM = {"$format": "csv", "$filter": "COUNTRY_CODE eq 'IDN'"}
ATRIBUSI_WHO = ("Sumber: WHO FluID/FluNet (Global Influenza Surveillance and Response System), "
                "diunduh dari xmart-api-public.who.int. Atribusi wajib; bukan endorsement WHO.")

FID_FIELD = {
    "ILI_CASE": "ili_kasus", "ILI_OUTPATIENTS": "ili_kunjungan", "SARI_CASE": "sari_kasus",
    "SARI_INPATIENTS": "sari_rawat_inap", "SARI_DEATHS": "sari_kematian",
}
FID_SITUS = {"ILI_NB_SITES": "ili_situs", "SARI_NB_SITES": "sari_situs"}
UMUR_DASAR = ["0TO0", "1TO4", "5TO14", "UNKNOWN"]
SKEMA_RINCI = ["15TO49", "50TO64", "65TO"]
SKEMA_KASAR = ["15TO59", "60TO"]

FNT_FIELD = {
    "SPEC_PROCESSED_NB": "flu_diperiksa", "INF_ALL": "flu_positif", "INF_A": "flu_a", "INF_B": "flu_b",
    "AH1N12009": "flu_h1n1pdm", "AH3": "flu_h3", "AH5": "flu_h5", "RSV_PROCESSED": "rsv_diperiksa",
    "RSV": "rsv_positif",
}


def _angka(v):
    if v is None:
        return None
    v = str(v).strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


WAJIB_FLUID = {"ISO_YEAR", "ISO_WEEK", "AGEGROUP_CODE", "ILI_CASE", "SARI_CASE"}
WAJIB_FLUNET = {"ISO_YEAR", "ISO_WEEK", "SPEC_PROCESSED_NB", "INF_ALL"}


def _baca_csv(isi, wajib=()):
    """CSV FluMart -> list dict. Format berubah (HTML galat, kolom wajib hilang) -> ValueError (gagal keras,
    supaya tidak diam-diam menyimpan nol baris)."""
    teks = isi.decode("utf-8-sig") if isinstance(isi, bytes) else isi
    r = csv.DictReader(io.StringIO(teks))
    kolom = set(r.fieldnames or [])
    if wajib and not set(wajib) <= kolom:
        raise ValueError(f"Format WHO FluMart berubah: kolom {sorted(set(wajib) - kolom)} tidak ada "
                         f"(awal isi: {teks[:80]!r})")
    return list(r)


def parse_fluid(isi):
    """-> {(tahun, minggu): {indikator: nilai}}, {(tahun, minggu): [catatan]}."""
    per_minggu = defaultdict(dict)
    for r in _baca_csv(isi, WAJIB_FLUID):
        if r.get("COUNTRY_CODE") not in (None, "", "IDN"):
            continue
        try:
            k = (int(r["ISO_YEAR"]), int(r["ISO_WEEK"]))
        except (KeyError, ValueError):
            continue
        g = (r.get("AGEGROUP_CODE") or "").strip().upper()
        per_minggu[k].setdefault(g, []).append(r)
    hasil, catatan = {}, defaultdict(list)
    for k, grup in per_minggu.items():
        nilai = {}
        for f, ind in FID_FIELD.items():
            total = [_angka(r.get(f)) for r in grup.get("ALL", [])]
            total = [v for v in total if v is not None]
            umur = {g: sum(v for v in (_angka(r.get(f)) for r in rs) if v is not None)
                    for g, rs in grup.items() if g != "ALL" and any(_angka(r.get(f)) is not None for r in rs)}
            rinci = [g for g in SKEMA_RINCI if g in umur]
            kasar = [g for g in SKEMA_KASAR if g in umur]
            if rinci and kasar:
                catatan[k].append(f"{f}: dua skema umur dewasa terisi; dipakai skema rinci")
            dewasa = rinci or kasar
            jumlah = None
            if umur:
                jumlah = sum(umur[g] for g in UMUR_DASAR + dewasa if g in umur)
            if total:
                if len(set(total)) > 1:
                    catatan[k].append(f"{f}: baris All ganda berbeda {total}; dipakai yang terbesar")
                nilai[ind] = max(total)
                if jumlah is not None and abs(jumlah - nilai[ind]) > 0.5:
                    catatan[k].append(f"{f}: All={nilai[ind]:g} ≠ jumlah umur={jumlah:g} (dipakai All)")
            elif jumlah is not None:
                nilai[ind] = jumlah
                catatan[k].append(f"{f}: tanpa baris All, dijumlahkan dari kelompok umur")
        for f, ind in FID_SITUS.items():
            semua = [_angka(r.get(f)) for r in grup.get("ALL", [])]
            semua = [v for v in semua if v is not None]
            if not semua:
                semua = [v for g, rs in grup.items() for v in (_angka(r.get(f)) for r in rs) if v is not None]
            if semua:
                nilai[ind] = max(semua)
        if nilai:
            hasil[k] = nilai
    return hasil, catatan


def parse_flunet(isi):
    hasil = defaultdict(dict)
    catatan = defaultdict(list)
    asal = defaultdict(set)
    for r in _baca_csv(isi, WAJIB_FLUNET):
        if r.get("COUNTRY_CODE") not in (None, "", "IDN"):
            continue
        try:
            k = (int(r["ISO_YEAR"]), int(r["ISO_WEEK"]))
        except (KeyError, ValueError):
            continue
        asal[k].add(r.get("ORIGIN_SOURCE") or "?")
        for f, ind in FNT_FIELD.items():
            v = _angka(r.get(f))
            if v is not None:
                hasil[k][ind] = hasil[k].get(ind, 0) + v
    for k, a in asal.items():
        if len(a) > 1:
            catatan[k].append("dijumlahkan dari ORIGIN_SOURCE: " + ", ".join(sorted(a)))
    return dict(hasil), catatan


class _WhoDasar(Konektor):
    tingkat = "nasional"
    resolusi = "mingguan (ISO)"
    lisensi = ATRIBUSI_WHO
    url = ""

    def parse(self, isi):  # pragma: no cover
        raise NotImplementedError

    def tarik(self, ambil):
        isi, arsip = ambil.ambil(self.url, params=PARAM, timeout=180)
        data, catatan = self.parse(isi)
        self.detail["sha256"] = arsip.sha256 if arsip else None
        self.detail["minggu_di_sumber"] = len(data)
        sumber = SumberData.objects.get(pk=self.sumber_data)
        objek = []
        for (t, m), nilai in sorted(data.items()):
            if self.sejak and (t, m) < tuple(self.sejak):
                continue
            cat = "; ".join(catatan.get((t, m), []))[:200]
            for ind, v in nilai.items():
                objek.append(SeriKonteks(sumber=sumber, tingkat="nasional", kode="IDN", nama="Indonesia",
                                         indikator=ind, tahun=t, minggu=m, nilai=v, catatan=cat,
                                         tarikan=ambil.tarikan, is_sintetis=False))
            self.periode(f"{t}-W{m:02d}")
        objek = self.validasi(objek)
        SeriKonteks.objects.bulk_create(
            objek, batch_size=2000, update_conflicts=True,
            unique_fields=["sumber", "tingkat", "kode", "indikator", "tahun", "minggu", "is_sintetis"],
            update_fields=["nilai", "catatan", "tarikan", "nama"])
        self.baris = len(objek)
        self.detail["catatan_contoh"] = [f"{k[0]}-W{k[1]:02d}: {'; '.join(v)}" for k, v in sorted(catatan.items())[-5:]]


class FluID(_WhoDasar):
    kode = "who_fluid"
    nama = "WHO FluID — ILI/SARI nasional"
    sumber_data = "who_fluid"
    url = URL_FID
    url_info = "https://www.who.int/tools/flunet"

    def parse(self, isi):
        return parse_fluid(isi)


class FluNet(_WhoDasar):
    kode = "who_flunet"
    nama = "WHO FluNet — virologi influenza/RSV nasional"
    sumber_data = "who_flunet"
    url = URL_FNT
    url_info = "https://www.who.int/tools/flunet"

    def parse(self, isi):
        return parse_flunet(isi)
