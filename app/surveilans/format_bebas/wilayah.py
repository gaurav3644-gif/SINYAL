"""Pencocokan nama/kode kab/kota ke referensi Kemendagri.

Urutan: (1) kode 4 digit (boleh '32.01'), (2) alias tersimpan (hasil pemetaan manual analis),
(3) nama dasar persis + jenis (Kab/Kota), (4) fuzzy (rapidfuzz) dengan ambang 88.
Prefiks 'Kab.', 'Kabupaten', 'Kota', 'Kodya', '(Kab)' dibaca sebagai JENIS lalu dibuang.
Nama tanpa jenis yang cocok ke >1 wilayah (mis. 'Bekasi') dianggap ambigu, kecuali konteks
provinsi/jenis memutuskan -> masuk daftar pemetaan manual.
"""
import json
import re
from functools import lru_cache

from django.conf import settings
from rapidfuzz import fuzz, process

from .normalisasi import norm_teks

AMBANG_FUZZY = 88

POLA_KAB = r"\b(kabupaten|kab|kb|regency)\b"
POLA_KOTA = r"\b(kota|kotamadya|kodya|kotamadia|city|kt)\b"


def pisah_jenis(nama):
    """'KABUPATEN BOGOR' -> ('Kabupaten', 'bogor'); 'Bogor (Kota)' -> ('Kota', 'bogor')."""
    s = norm_teks(nama)
    jenis = None
    if re.search(POLA_KOTA, s):
        jenis = "Kota"
        s = re.sub(POLA_KOTA, " ", s)
    if re.search(POLA_KAB, s):
        jenis = "Kabupaten"
        s = re.sub(POLA_KAB, " ", s)
    s = re.sub(r"\b(adm|administrasi|prov|provinsi)\b", " ", s)
    return jenis, re.sub(r"\s+", " ", s).strip()


def _berkas_referensi():
    p = settings.BASE_DIR / "data" / "referensi_kemendagri_nasional.json"
    if not p.exists():  # cadangan lama (hanya Jabar & Banten)
        p = settings.BASE_DIR / "data" / "referensi_kemendagri_jabar_banten.json"
    return json.load(open(p, encoding="utf-8"))


@lru_cache(maxsize=1)
def referensi():
    data = _berkas_referensi()["wilayah"]
    return [{"kode": k, "dasar": norm_teks(n), "nama": n, "jenis": j, "provinsi": pv} for k, n, j, pv in data]


# Ejaan provinsi yang lazim di sumber (SKDR, Sitrep PKH, WHO) -> kode Kemendagri
ALIAS_PROVINSI = {
    "jakarta": "31", "dki jakarta": "31", "dki": "31", "daerah khusus jakarta": "31",
    "di yogyakarta": "34", "diy": "34", "yogyakarta": "34", "d i yogyakarta": "34",
    "bangka belitung": "19", "kep bangka belitung": "19", "babel": "19",
    "kep riau": "21", "kepri": "21", "ntb": "52", "ntt": "53",
    "papua barat daya": "96", "papua pegunungan": "95", "papua tengah": "94", "papua selatan": "93",
}


@lru_cache(maxsize=1)
def _provinsi():
    data = _berkas_referensi().get("provinsi")
    if not data:
        data = sorted({(r["kode"][:2], r["provinsi"]) for r in referensi()})
    return [(k, n, norm_teks(n)) for k, n in data]


def nama_provinsi(kode):
    for k, n, _ in _provinsi():
        if k == kode:
            return n
    return kode


def kode_provinsi(nama):
    """'JAWA BARAT' / 'Di Yogyakarta' / 'DKI Jakarta' -> '32' / '34' / '31' (None bila tidak dikenal)."""
    if not nama:
        return None
    s = norm_teks(nama)
    s = re.sub(r"^(provinsi|prov)\s+", "", s)
    if s in ALIAS_PROVINSI:
        return ALIAS_PROVINSI[s]
    for k, n, nn in _provinsi():
        if nn == s:
            return k
    pil = {k: nn for k, _, nn in _provinsi()}
    h = process.extractOne(s, pil, scorer=fuzz.ratio)
    return h[2] if h and h[1] >= 88 else None


def nama_lengkap(kode):
    for r in referensi():
        if r["kode"] == kode:
            return ("Kab. " if r["jenis"] == "Kabupaten" else "Kota ") + r["nama"]
    return kode


def norm_alias(nama):
    return norm_teks(nama)


class Pencocok:
    def __init__(self, alias=None, provinsi_konteks=None):
        self.ref = referensi()
        self.kode_set = {r["kode"] for r in self.ref}
        self.alias = alias or {}             # {alias_norm: kode}
        self.provinsi = provinsi_konteks     # mis. "Jawa Barat" bila dominan di file

    def cocok_kode(self, v):
        s = str(v).strip() if v is not None else ""
        if isinstance(v, float) and v.is_integer():
            s = str(int(v))
        s = s.replace(".", "").replace(" ", "")
        m = re.fullmatch(r"(\d{4})(\d{2,6})?", s)
        if m and m[1][:2] in ("11", "12", "13", "14", "15", "16", "17", "18", "19", "21", "31", "32", "33", "34",
                               "35", "36", "51", "52", "53", "61", "62", "63", "64", "65", "71", "72", "73", "74",
                               "75", "76", "81", "82", "91", "92", "93", "94", "95", "96"):
            return m[1]
        return None

    def cocokkan(self, nama, provinsi=None):
        """Kembalikan dict: kode|None, metode, skor, saran(list)."""
        if nama is None or not str(nama).strip():
            return {"kode": None, "metode": "kosong", "skor": 0, "saran": []}
        k = self.cocok_kode(nama)
        if k:
            return {"kode": k, "metode": "kode", "skor": 100, "saran": []}
        a = self.alias.get(norm_alias(nama))
        if a:
            return {"kode": a, "metode": "alias", "skor": 100, "saran": []}
        utuh = [r for r in self.ref if r["dasar"] == norm_teks(nama)]
        if len(utuh) == 1 and re.search(POLA_KOTA, utuh[0]["dasar"]):  # mis. 'Lima Puluh Kota' (kabupaten)
            return {"kode": utuh[0]["kode"], "metode": "nama", "skor": 100, "saran": []}
        jenis, dasar = pisah_jenis(nama)
        if not dasar:
            return {"kode": None, "metode": "kosong", "skor": 0, "saran": []}
        kp_kode = kode_provinsi(provinsi) if provinsi else None
        kandidat = [r for r in self.ref if jenis is None or r["jenis"] == jenis]
        if kp_kode:
            kp = [r for r in kandidat if r["kode"][:2] == kp_kode]
            kandidat = kp or kandidat
        persis = [r for r in kandidat if r["dasar"] == dasar]
        if len(persis) > 1 and self.provinsi:
            persis = [r for r in persis if r["provinsi"] == self.provinsi] or persis
        if len(persis) == 1:
            return {"kode": persis[0]["kode"], "metode": "nama" if jenis else "nama (tanpa jenis)", "skor": 100, "saran": []}
        if len(persis) > 1:
            return {"kode": None, "metode": "ambigu", "skor": 100,
                    "saran": [r["kode"] for r in persis]}
        pilihan = {i: r["dasar"] for i, r in enumerate(kandidat)}
        hasil = process.extract(dasar, pilihan, scorer=fuzz.ratio, limit=3)
        saran = [kandidat[i]["kode"] for _, s, i in hasil if s >= 60]
        if hasil and hasil[0][1] >= AMBANG_FUZZY:
            terbaik = [kandidat[i] for _, s, i in hasil if s == hasil[0][1]]
            if len({r["dasar"] for r in terbaik}) == 1 and (len(terbaik) == 1 or jenis):
                return {"kode": terbaik[0]["kode"], "metode": "fuzzy", "skor": round(hasil[0][1]), "saran": []}
            return {"kode": None, "metode": "ambigu", "skor": round(hasil[0][1]), "saran": [r["kode"] for r in terbaik]}
        return {"kode": None, "metode": "tidak cocok", "skor": round(hasil[0][1]) if hasil else 0, "saran": saran}

    def skor_kolom_nama(self, nilai):
        """Proporsi nilai teks yang cocok (atau hampir cocok) ke nama wilayah referensi."""
        teks = [v for v in nilai if isinstance(v, str) and v.strip() and not re.fullmatch(r"[\d.,\s]+", v)]
        if not teks:
            return 0.0
        ok = 0
        for v in teks[:80]:
            h = self.cocokkan(v)
            if h["kode"] or h["metode"] == "ambigu" or h["skor"] >= 75:
                ok += 1
        return ok / min(len(teks), 80) * (len(teks) / max(1, len(nilai)))
