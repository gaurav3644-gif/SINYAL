"""Deteksi baris header & tebakan kolom berbasis aturan (kamus sinonim + rapidfuzz + pola isi)."""
import re
from statistics import mean

from rapidfuzz import fuzz

from .normalisasi import (hasil_lab, kosong, ke_angka, ke_int, norm_spesies, norm_teks, parse_minggu,
                          parse_tanggal)

ABAIKAN = ""

# kunci: (label, jenis isi, sinonim)
FIELD = {
    "kode_wilayah": ("Kode wilayah (Kemendagri)", "kode", ["kode wilayah", "kode kab", "kode kabupaten", "kode kab kota",
                     "kd kab", "kode kemendagri", "kode bps", "id kab", "kab code", "district code", "regency code", "kode"]),
    "nama_wilayah": ("Nama kab/kota", "wilayah", ["kabupaten", "kabupaten kota", "kab kota", "kab", "kota", "kabkota",
                     "nama kabupaten", "nama kab", "wilayah", "lokasi kabupaten", "district", "regency", "city", "daerah"]),
    "provinsi": ("Provinsi (konteks)", "provinsi", ["provinsi", "prov", "province"]),
    "tanggal": ("Tanggal (dikonversi ke minggu ISO)", "tanggal", ["tanggal", "tgl", "tanggal laporan", "tgl laporan",
                "tanggal kejadian", "tanggal onset", "tgl onset", "tanggal rawat", "tgl kunjungan", "tanggal pengambilan",
                "date", "report date", "onset date", "waktu"]),
    "tahun": ("Tahun", "tahun", ["tahun", "thn", "year", "th"]),
    "minggu": ("Minggu (ISO/epid)", "minggu", ["minggu", "minggu ke", "minggu epid", "minggu epidemiologi", "mg",
               "epi week", "epiweek", "week", "periode minggu", "pekan"]),
    "jumlah_ili": ("Jumlah ILI", "hitung", ["ili", "jumlah ili", "kasus ili", "influenza like illness", "ili kasus",
                   "penyakit serupa influenza", "psi"]),
    "jumlah_sari": ("Jumlah SARI", "hitung", ["sari", "jumlah sari", "kasus sari", "severe acute respiratory infection",
                    "ispa berat", "suspek zoonosis pernapasan"]),
    "spesimen_diperiksa": ("Spesimen diperiksa (manusia)", "hitung", ["spesimen", "spesimen diperiksa", "jumlah spesimen",
                           "spesimen diambil", "specimens tested", "jumlah sampel manusia", "swab diperiksa"]),
    "influenza_positif": ("Influenza positif (manusia)", "hitung", ["influenza positif", "flu positif", "positif influenza",
                          "positif flu", "influenza positive", "hasil positif influenza"]),
    "spesies": ("Spesies / jenis hewan", "spesies", ["spesies", "jenis hewan", "hewan", "species", "komoditas",
                "jenis ternak", "kelompok satwa", "animal"]),
    "jumlah_sakit": ("Jumlah hewan sakit", "hitung", ["sakit", "jumlah sakit", "jml sakit", "hewan sakit", "kasus hewan",
                     "sick", "morbiditas"]),
    "jumlah_mati_mendadak": ("Jumlah mati mendadak", "hitung", ["mati", "jumlah mati", "jml mati", "mati mendadak",
                             "kematian", "kematian mendadak", "dead", "deaths", "mortalitas"]),
    "sampel_diperiksa": ("Sampel hewan diperiksa", "hitung", ["sampel", "jumlah sampel", "jml sampel", "sampel diperiksa",
                         "samples tested"]),
    "lab_positif": ("Lab zoonosis positif (jumlah)", "hitung", ["lab positif", "positif", "jumlah positif",
                    "sampel positif", "hasil positif"]),
    "hasil_lab": ("Hasil lab (teks positif/negatif)", "hasil_lab", ["hasil lab", "hasil laboratorium", "hasil uji",
                  "hasil pemeriksaan", "lab result", "status lab", "hasil"]),
    "curah_hujan_mm": ("Curah hujan (mm)", "hujan", ["curah hujan", "hujan", "ch", "rr", "rainfall", "precip",
                       "precipitation", "presipitasi", "hujan mm"]),
    "suhu_rata_c": ("Suhu rata-rata (°C)", "suhu", ["suhu", "suhu rata rata", "temperatur", "temperature", "tavg",
                    "t rata", "t2m", "suhu udara"]),
    "sumber": ("Sumber / sistem", "sumber", ["sumber", "sumber data", "sistem", "source", "aplikasi"]),
}
# Nama kolom yang sengaja diabaikan (lebih rinci dari kab/kota, identitas, atau keterangan)
SINONIM_ABAIKAN = ["no", "nomor", "no urut", "kecamatan", "kec", "desa", "kelurahan", "desa kelurahan", "puskesmas",
                   "fasyankes", "rumah sakit", "nama", "nama pasien", "nama pemilik", "nik", "alamat", "no hp", "telepon",
                   "keterangan", "catatan", "ket", "id laporan", "no laporan", "pelapor", "petugas", "diagnosa sementara",
                   "diagnosa", "gejala", "umur", "usia", "jenis kelamin", "jk", "rt", "rw", "dusun", "id", "total"]
POLA_PII = r"\b(nama pasien|nama pemilik|nama|nik|alamat|no hp|telepon|tanggal lahir|tgl lahir)\b"

AMBANG_PETAKAN = 0.45
AMBANG_YAKIN = 0.70


def opsi_field():
    return [(ABAIKAN, "— abaikan —")] + [(k, v[0]) for k, v in FIELD.items()]


def _isi(v):
    return not kosong(v)


def _teks_header(v):
    if v is None:
        return False
    if isinstance(v, str):
        s = v.strip()
        return bool(s) and ke_angka(s) is None and parse_tanggal(s) is None
    return False


def deteksi_header(rows, maks=30):
    """Kembalikan (indeks_baris_header, jumlah_baris_header 1|2). Baris judul (1 nilai unik
    karena sel gabungan) dilewati. Header = baris pertama yang banyak teks unik & diikuti data."""
    if not rows:
        return 0, 1
    lebar = max(len(r) for r in rows)
    terbaik, skor_terbaik = 0, -1
    for i, r in enumerate(rows[:maks]):
        nilai = [v for v in r if _isi(v)]
        unik = {norm_teks(v) for v in nilai}
        if len(unik) < 2:
            continue
        teks = len({norm_teks(v) for v in r if _teks_header(v)})
        bawah = rows[i + 1:i + 6]
        angka_bawah = mean([sum(1 for v in b if ke_angka(v) is not None or parse_tanggal(v, False)) /
                            max(1, sum(1 for v in b if _isi(v))) for b in bawah]) if bawah else 0
        skor = teks / max(lebar, 1) + 0.6 * angka_bawah + 0.15 * (len(nilai) / max(lebar, 1))
        if teks >= 2 and skor > skor_terbaik + 0.05:
            terbaik, skor_terbaik = i, skor
    # Header dua tingkat: baris berikut juga dominan teks & baris header punya nilai berulang (sel gabungan)
    n = 1
    if terbaik + 1 < len(rows):
        h, b = rows[terbaik], rows[terbaik + 1]
        isi_b = [v for v in b if _isi(v)]
        teks_b = [v for v in isi_b if _teks_header(v)]
        ulang = len([v for v in h if _isi(v)]) > len({norm_teks(v) for v in h if _isi(v)})
        angka_b = [v for v in isi_b if ke_angka(v) is not None or parse_tanggal(v, False)]
        if isi_b and not angka_b and len(teks_b) / len(isi_b) >= 0.6 and len(teks_b) >= 2 and \
                (ulang or len(isi_b) < len(h)):
            n = 2
    return terbaik, n


def nama_kolom(rows, idx_header, n_header):
    """Gabungkan header 1-2 tingkat menjadi nama kolom; kolom tanpa nama diberi 'kolom_N'."""
    h = rows[idx_header]
    nama = []
    for c in range(len(h)):
        bagian = []
        for r in range(idx_header, idx_header + n_header):
            v = rows[r][c] if c < len(rows[r]) else None
            if _isi(v):
                s = str(v).strip()
                if not bagian or norm_teks(bagian[-1]) != norm_teks(s):
                    bagian.append(s)
        nama.append(" / ".join(bagian) if bagian else f"kolom_{c + 1}")
    return nama


def baris_total(r):
    for v in r[:4]:
        if isinstance(v, str) and re.match(r"^\s*(grand\s*)?(sub\s*)?(total|jumlah|jml|rekap)\b", v.strip(), re.I):
            return True
    return False


def baris_catatan(r):
    isi = [v for v in r if _isi(v)]
    if len(isi) == 1 and isinstance(isi[0], str) and len(isi[0]) > 25:
        return True
    return len({norm_teks(v) for v in isi}) == 1 and len(isi) > 2  # baris judul gabungan


KATA_UMUM = {"jumlah", "jml", "kasus", "banyaknya", "total", "count", "number", "of", "data", "nilai", "angka", "n"}


def buang_umum(s):
    t = [w for w in s.split() if w not in KATA_UMUM]
    return " ".join(t) if t else s


def skor_nama(nama_norm, field):
    if not nama_norm:
        return 0.0
    terbaik = 0.0
    nama_norm = buang_umum(nama_norm)
    for s in {buang_umum(x) for x in FIELD[field][2]}:
        if nama_norm == s:
            return 1.0
        if len(s) <= 3:  # singkatan pendek: hanya cocok sebagai kata utuh
            if re.search(rf"\b{s}\b", nama_norm):
                terbaik = max(terbaik, 0.9 if len(nama_norm.split()) <= 3 else 0.75)
            continue
        r = max(fuzz.ratio(nama_norm, s), fuzz.token_set_ratio(nama_norm, s) * 0.95) / 100
        terbaik = max(terbaik, r)
    return terbaik if terbaik >= 0.6 else terbaik * 0.5


def skor_abaikan(nama_norm):
    best = 0.0
    for s in SINONIM_ABAIKAN:
        if nama_norm == s:
            return 1.0
        if len(s) > 3 and fuzz.ratio(nama_norm, s) >= 90:
            best = max(best, 0.95)
        if len(s) > 4 and re.search(rf"\b{s}\b", nama_norm):
            best = max(best, 0.8)
    return best


def skor_isi(nilai, jenis, pencocok):
    """0..1: seberapa cocok isi kolom dengan jenis field."""
    isi = [v for v in nilai if _isi(v)]
    if not isi:
        return 0.0
    n = len(isi)
    cakupan = n / max(1, len(nilai))
    if jenis == "kode":
        return sum(1 for v in isi if pencocok.cocok_kode(v) in pencocok.kode_set) / n
    if jenis == "wilayah":
        return pencocok.skor_kolom_nama(nilai)
    if jenis == "provinsi":
        return sum(1 for v in isi if norm_teks(v) in ("jawa barat", "jabar", "banten")) / n
    if jenis == "tanggal":
        serial_ok = all(isinstance(v, (int, float)) for v in isi)
        return sum(1 for v in isi if parse_tanggal(v, izinkan_serial=serial_ok)) / n * cakupan
    if jenis == "tahun":
        return sum(1 for v in isi if (ke_int(v) or 0) in range(2000, 2040)) / n
    if jenis == "minggu":
        return sum(1 for v in isi if parse_minggu(v)) / n
    if jenis == "hitung":
        return sum(1 for v in isi if ke_int(v) is not None and ke_int(v) >= 0) / n
    if jenis == "spesies":
        return sum(1 for v in isi if isinstance(v, str) and norm_spesies(v)) / n
    if jenis == "hasil_lab":
        return sum(1 for v in isi if hasil_lab(v)) / n
    if jenis == "hujan":
        a = [ke_angka(v) for v in isi]
        return sum(1 for x in a if x is not None and 0 <= x <= 1000) / n
    if jenis == "suhu":
        a = [ke_angka(v) for v in isi]
        return sum(1 for x in a if x is not None and 10 <= x <= 40) / n
    if jenis == "sumber":
        kata = ("skdr", "sentinel", "size", "isikhnas", "sehatsatli", "chirps", "era5", "bmkg")
        return sum(1 for v in isi if any(k in norm_teks(v) for k in kata)) / n
    return 0.0


# bobot (nama, isi) per jenis isi; isi kuat untuk wilayah/tanggal/spesies, lemah untuk angka hitung
BOBOT = {"kode": (0.5, 0.5), "wilayah": (0.45, 0.55), "provinsi": (0.5, 0.5), "tanggal": (0.45, 0.55),
         "tahun": (0.6, 0.4), "minggu": (0.6, 0.4), "hitung": (0.8, 0.2), "spesies": (0.4, 0.6),
         "hasil_lab": (0.5, 0.5), "hujan": (0.8, 0.2), "suhu": (0.75, 0.25), "sumber": (0.5, 0.5)}
WAJIB_ISI = {"hitung": 0.6, "tahun": 0.8, "minggu": 0.6, "hujan": 0.6, "suhu": 0.6, "tanggal": 0.5}


def tebak_kolom(nama_kolom_list, kolom_nilai, pencocok):
    """Kembalikan list per kolom: {field, keyakinan, skor_nama, skor_isi, kandidat:[(field, skor)], pii}."""
    hasil = []
    matriks = []
    for c, nama in enumerate(nama_kolom_list):
        nn = norm_teks(nama)
        if nn.startswith("kolom "):
            nn = ""
        nilai = kolom_nilai[c]
        skor = {}
        rinci = {}
        for f, (_, jenis, _) in FIELD.items():
            sn = skor_nama(nn, f)
            si = skor_isi(nilai, jenis, pencocok)
            wn, wi = BOBOT[jenis]
            k = wn * sn + wi * si
            if jenis in WAJIB_ISI and si < WAJIB_ISI[jenis]:
                k *= 0.3
            if jenis in ("wilayah", "tanggal", "spesies", "kode") and si >= 0.8 and sn < 0.5:
                # isi sangat khas cukup untuk dipetakan walau nama kolom tidak dikenal,
                # tetapi keyakinan dibatasi < 0,70 agar tetap ditandai untuk dicek analis
                k = max(k, 0.45 + 0.2 * si)
            skor[f] = round(min(k, 1.0), 3)
            rinci[f] = (round(sn, 2), round(si, 2))
        ab = skor_abaikan(nn)
        pii = bool(re.search(POLA_PII, nn))
        matriks.append((c, skor, ab))
        hasil.append({"kolom": c, "nama": nama, "norm": nn, "skor": skor, "rinci": rinci, "abaikan_skor": ab,
                      "pii": pii, "field": ABAIKAN, "keyakinan": round(ab, 2) if ab else 0.0, "metode": "aturan"})
    # Penugasan rakus: pasangan (kolom, field) dengan skor tertinggi lebih dulu; satu field satu kolom.
    pasangan = sorted(((s, c, f) for c, skor, ab in matriks for f, s in skor.items() if s >= AMBANG_PETAKAN and s > ab),
                      reverse=True)
    dipakai_f, dipakai_c = set(), set()
    for s, c, f in pasangan:
        if f in dipakai_f or c in dipakai_c:
            continue
        hasil[c]["field"], hasil[c]["keyakinan"] = f, s
        dipakai_f.add(f)
        dipakai_c.add(c)
    for h in hasil:
        h["kandidat"] = sorted(((f, s) for f, s in h["skor"].items() if s >= 0.25), key=lambda x: -x[1])[:3]
        h["rendah"] = h["field"] != ABAIKAN and h["keyakinan"] < AMBANG_YAKIN
    return hasil
