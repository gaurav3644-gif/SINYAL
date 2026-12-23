"""Membaca tabel penduduk BPS (Excel/CSV unduhan) menjadi jumlah penduduk per kab/kota berkode Kemendagri.

Fungsi murni (mudah diuji); perintah `muat_penduduk_bps` yang menyimpannya ke basis data.

Tabel BPS biasanya berbentuk: judul di atas, kolom nama wilayah, lalu beberapa kolom angka (laki-laki, perempuan,
jumlah), dengan baris provinsi sebagai penanda blok dan baris total Indonesia. Pembaca ini:
  * mencari kolom nama wilayah (yang paling banyak cocok dengan referensi Kemendagri) dan kolom jumlah penduduk;
  * memakai baris provinsi sebagai KONTEKS (mis. 'Bekasi' di Jawa Barat) dan melewati baris total;
  * mencocokkan nama/kode lewat pencocok yang sama dengan unggahan format bebas (kode, alias, nama, fuzzy);
  * melaporkan semua yang belum cocok agar bisa diperiksa, tidak menebak diam-diam.
"""
import re

from .format_bebas.normalisasi import norm_teks
from .format_bebas.wilayah import ALIAS_PROVINSI, Pencocok, _provinsi, nama_lengkap

NAMA_PROVINSI = {pn for _, _, pn in _provinsi()} | set(ALIAS_PROVINSI)
KATA_BUKAN_WILAYAH = re.compile(r"\b(indonesia|nasional|jumlah|total|catatan|sumber|keterangan)\b")
HEADER_BURUK = re.compile(r"laki|perempuan|pria|wanita|persen|%|rasio|kepadatan|laju|pertumbuhan|km|luas|sex")
HEADER_BAIK = re.compile(r"jumlah|total|penduduk")


def parse_jumlah(v):
    """Angka dari sel Excel/CSV: int/float, '1.234.567', '1,234,567', '1 234 567'. None bila bukan angka."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(round(v)) if v == v else None
    s = re.sub(r"[^\d.,\-]", "", str(v).replace(" ", " ").strip())
    if not s or s in ("-", ".", ","):
        return None
    if re.fullmatch(r"-?\d{1,3}([.,]\d{3})+", s):          # pemisah ribuan
        s = re.sub(r"[.,]", "", s)
    elif "," in s and "." not in s:                        # koma desimal
        s = s.replace(",", ".")
    try:
        return int(round(float(s)))
    except ValueError:
        return None


def _teks(v):
    return str(v).strip() if v is not None else ""


def _kolom_angka(rows, mulai):
    """Indeks kolom yang mayoritas selnya angka besar (>= 1000) pada baris data."""
    if not rows:
        return []
    lebar = max(len(r) for r in rows)
    hasil = []
    for j in range(lebar):
        nilai = [parse_jumlah(r[j]) for r in rows[mulai:] if j < len(r) and r[j] is not None]
        nilai = [x for x in nilai if x is not None]
        if len(nilai) >= 5 and sum(1 for x in nilai if x >= 1000) / len(nilai) >= 0.6:
            hasil.append(j)
    return hasil


def _header_kolom(rows, j, awal_data):
    """Gabungan teks sel di atas baris data pada kolom j (judul bertingkat)."""
    return " ".join(_teks(rows[i][j]) for i in range(max(0, awal_data - 6), awal_data)
                    if j < len(rows[i]) and rows[i][j] is not None and not isinstance(rows[i][j], (int, float))).strip()


def _cocokkan_bps(pencocok, nama, prov_ctx):
    """Pencocokan dengan kebiasaan penulisan BPS:
      * nama tanpa awalan yang kembar kabupaten/kota (mis. 'Bogor') = kabupaten; kotanya ditulis 'Kota Bogor';
      * blok provinsi lama (mis. Papua sebelum pemekaran) memuat kab/kota yang kini di provinsi baru: coba tanpa provinsi."""
    h = pencocok.cocokkan(nama, provinsi=prov_ctx)
    if h["kode"]:
        return h
    if prov_ctx:
        h2 = pencocok.cocokkan(nama)
        if h2["kode"]:
            return h2
        h = h2 if h2["saran"] else h
    if not re.match(r"^(kab|kota|kabupaten)\b", norm_teks(nama)):
        kab = [k for k in h["saran"] if nama_lengkap(k).startswith("Kab.")]
        kota = [k for k in h["saran"] if nama_lengkap(k).startswith("Kota")]
        if len(kab) == 1 and len(kota) == 1 and len(h["saran"]) == 2:
            return {**h, "kode": kab[0], "metode": "kabupaten (nama tanpa awalan)"}
    return h


def tabel_ke_baris(rows, pencocok, kolom_jumlah=None, tahun=None, satuan=1):
    """Satu lembar -> hasil. `kolom_jumlah`: indeks (int) atau potongan teks judul. Mengembalikan dict laporan."""
    lap = {"kolom_nama": None, "kolom_jumlah": None, "judul_jumlah": "", "cocok": [], "belum_cocok": [], "ganda": [],
           "dilewati": 0}
    if not rows:
        return lap
    # 1) kolom nama wilayah: skor tertinggi terhadap referensi
    lebar = max(len(r) for r in rows)
    skor = {j: pencocok.skor_kolom_nama([r[j] for r in rows if j < len(r)]) for j in range(lebar)}
    kolom_nama = max(skor, key=skor.get)
    if skor[kolom_nama] < 0.2:
        return lap
    # 2) awal data = baris pertama yang namanya cocok dan punya angka besar di kolom angka
    angka = _kolom_angka(rows, 0)
    awal = next((i for i, r in enumerate(rows) if kolom_nama < len(r) and r[kolom_nama] is not None
                 and any(j < len(r) and (parse_jumlah(r[j]) or 0) >= 1000 for j in angka)
                 and pencocok.cocokkan(r[kolom_nama])["kode"]), 0)
    angka = [j for j in _kolom_angka(rows, awal) if j != kolom_nama]
    if not angka:
        return lap
    # 3) pilih kolom jumlah
    pilih = None
    if kolom_jumlah is not None:
        if isinstance(kolom_jumlah, int) or str(kolom_jumlah).isdigit():
            pilih = int(kolom_jumlah)
        else:
            pilih = next((j for j in range(lebar) if str(kolom_jumlah).lower() in _header_kolom(rows, j, awal).lower()), None)
    if pilih is None:
        def nilai(j):
            h = _header_kolom(rows, j, awal).lower()
            jml = sum(x or 0 for x in (parse_jumlah(r[j]) for r in rows[awal:] if j < len(r)))
            s = (3 if HEADER_BAIK.search(h) else 0) + (2 if tahun and str(tahun) in h else 0) - (5 if HEADER_BURUK.search(h) else 0)
            return (s, jml)
        pilih = max(angka, key=nilai)
    lap["kolom_nama"], lap["kolom_jumlah"] = kolom_nama, pilih
    lap["judul_jumlah"] = _header_kolom(rows, pilih, awal)
    # 4) baris data
    prov_ctx, terlihat = None, {}
    mulai = awal
    if awal > 0 and kolom_nama < len(rows[awal - 1]) and norm_teks(_teks(rows[awal - 1][kolom_nama])) in NAMA_PROVINSI:
        mulai = awal - 1        # baris provinsi tepat sebelum data pertama: ikut dibaca agar konteks provinsinya terpasang
    for r in rows[mulai:]:
        if kolom_nama >= len(r) or r[kolom_nama] is None:
            continue
        nama = _teks(r[kolom_nama])
        jml = parse_jumlah(r[pilih]) if pilih < len(r) else None
        nn = norm_teks(nama)
        if nn in NAMA_PROVINSI and not re.match(r"^(kab|kota|kabupaten)\b", nn):
            # nama yang sama dengan blok provinsi yang sedang berjalan (mis. 'Gorontalo' di blok Gorontalo) = kabupaten
            if not (prov_ctx and norm_teks(prov_ctx) == nn):
                prov_ctx = nama                  # baris provinsi = penanda blok
                lap["dilewati"] += 1
                continue
        if KATA_BUKAN_WILAYAH.search(nn) or jml is None:
            lap["dilewati"] += 1
            continue
        h = _cocokkan_bps(pencocok, nama, prov_ctx)
        jml = jml * satuan
        if h["kode"]:
            if h["kode"] in terlihat:
                lap["ganda"].append({"nama": nama, "kode": h["kode"], "jumlah": jml, "pertama": terlihat[h["kode"]]})
                continue
            terlihat[h["kode"]] = jml
            lap["cocok"].append({"nama": nama, "kode": h["kode"], "jumlah": jml, "metode": h["metode"]})
        else:
            lap["belum_cocok"].append({"nama": nama, "jumlah": jml, "provinsi": prov_ctx, "metode": h["metode"],
                                       "saran": [f"{k} ({nama_lengkap(k)})" for k in h["saran"][:3]]})
    return lap


def baca_dan_ekstrak(nama_berkas, isi, alias=None, lembar=None, kolom_jumlah=None, tahun=None, satuan=1):
    """Baca berkas (xlsx/xls/csv) lalu pilih lembar terbaik (paling banyak wilayah cocok) kecuali `lembar` ditentukan."""
    from .format_bebas.pembaca import baca_berkas
    lembar_semua = baca_berkas(nama_berkas, isi)
    pencocok = Pencocok(alias=alias or {})
    kandidat = {lembar: lembar_semua[lembar]} if lembar and lembar in lembar_semua else lembar_semua
    terbaik, nama_terbaik = None, None
    for nama, rows in kandidat.items():
        lap = tabel_ke_baris(rows, pencocok, kolom_jumlah=kolom_jumlah, tahun=tahun, satuan=satuan)
        if terbaik is None or len(lap["cocok"]) > len(terbaik["cocok"]):
            terbaik, nama_terbaik = lap, nama
    terbaik = terbaik or {"cocok": [], "belum_cocok": [], "ganda": [], "dilewati": 0, "kolom_nama": None,
                          "kolom_jumlah": None, "judul_jumlah": ""}
    terbaik["lembar"] = nama_terbaik
    terbaik["lembar_tersedia"] = list(lembar_semua)
    terbaik["total"] = sum(b["jumlah"] for b in terbaik["cocok"])
    return terbaik
