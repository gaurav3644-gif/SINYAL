"""Generator DATA CONTOH / SINTETIS (bukan data nyata).

Deterministik (seed tetap). Menghasilkan CSV per sumber dalam format ekspor masing-masing,
yang lalu diimpor lewat jalur validasi yang sama dengan unggahan biasa.

Skenario yang ditanam (semua fiktif):
  A. Kab. Bogor 2026-W36..W40: kematian unggas mendadak + lab positif (W36), kenaikan ILI/SARI
     (W37-W40), curah hujan sangat tinggi (W37-W39)  -> skor 3 (prioritas).
     Kota Depok ikut naik ILI W38-W40 (tetangga Bogor) -> skor 2-3.
  B. Kab. Lebak 2026-W33..W34: kematian kelelawar (SEHATSATLI) + ILI naik -> skor 2.
  C. Kab. Karawang 2026-W40..W41: ILI naik + anomali hujan/suhu, tanpa sinyal hewan -> skor 2.
  D. Kab. Pandeglang berhenti melapor SKDR sejak 2026-W30 -> tampak di Kelengkapan, bukan "nol kasus".
  E. Kab. Serang 2025-W05: kematian unggas + ILI naik (riwayat sinyal 2025).
"""
import csv
import io
import math
import random
from datetime import date

from .sumber import header_template

TAHUN_AWAL = 2023
LABEL = "DATA_CONTOH_SINTETIS"


def minggu_terakhir_lengkap(hari_ini=None):
    hari_ini = hari_ini or date.today()
    o = hari_ini.toordinal() - hari_ini.weekday() - 7  # Senin minggu lalu
    t, m, _ = date.fromordinal(o).isocalendar()
    return t, m


def daftar_minggu(akhir):
    o = date.fromisocalendar(TAHUN_AWAL, 1, 1).toordinal()
    o_akhir = date.fromisocalendar(*akhir, 1).toordinal()
    while o <= o_akhir:
        t, m, _ = date.fromordinal(o).isocalendar()
        yield t, m
        o += 7


def poisson(rng, lam):
    if lam <= 0:
        return 0
    if lam > 30:
        return max(0, int(round(rng.gauss(lam, math.sqrt(lam)))))
    L, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def musim(m, puncak=4, amp=0.35):
    """Faktor musiman: puncak sekitar minggu 4 (musim hujan)."""
    return 1 + amp * math.cos(2 * math.pi * (m - puncak) / 52)


# Karakteristik wilayah fiktif-tapi-masuk-akal: (dasar ILI SKDR, faktor hujan, suhu dasar)
PROFIL = {
    "3201": (120, 1.45, 25.5), "3202": (90, 1.30, 25.0), "3203": (85, 1.25, 24.5), "3204": (110, 1.05, 23.0),
    "3214": (45, 1.00, 26.0), "3215": (95, 0.85, 27.5), "3216": (115, 0.80, 27.8), "3271": (60, 1.50, 25.0),
    "3272": (25, 1.25, 24.5), "3273": (130, 1.00, 23.5), "3275": (100, 0.80, 28.0), "3276": (95, 1.10, 27.0),
    "3277": (40, 1.00, 23.5), "3601": (55, 1.10, 27.0), "3602": (60, 1.30, 26.5), "3603": (125, 0.85, 27.8),
    "3604": (70, 0.90, 27.5), "3671": (90, 0.85, 28.0), "3672": (30, 0.90, 27.8),
}
SENTINEL = ["3201", "3273", "3276", "3603", "3604", "3671"]
BABI = ["3201", "3215"]
SATWA = ["3201", "3202", "3203", "3601", "3602"]


def _skenario_manusia(kode, t, m):
    f = 1.0
    if t == 2026:
        if kode == "3201" and 37 <= m <= 40:
            f = {37: 1.7, 38: 2.1, 39: 2.0, 40: 1.6}[m]
        if kode == "3276" and 38 <= m <= 40:
            f = 1.7
        if kode == "3602" and 33 <= m <= 34:
            f = 1.8
        if kode == "3215" and 40 <= m <= 41:
            f = 1.75
    if t == 2025 and kode == "3604" and 5 <= m <= 6:
        f = 1.8
    return f


def generate(akhir=None, seed=20261015):
    """Kembalikan {kode_sumber: (nama_file, isi_csv_str)}."""
    rng = random.Random(seed)
    akhir = akhir or minggu_terakhir_lengkap()
    minggu = list(daftar_minggu(akhir))
    baris = {k: [] for k in ("sentinel_ili_sari", "skdr", "size", "isikhnas", "sehatsatli", "chirps", "era5")}

    for t, m in minggu:
        for kode, (dasar, f_hujan, suhu0) in PROFIL.items():
            fs = musim(m)
            fx = _skenario_manusia(kode, t, m)
            # --- SKDR (semua wilayah, kadang tidak melapor)
            hilang = rng.random() < 0.03
            if kode == "3601" and t == 2026 and m >= 30:
                hilang = True
            if kode == "3672" and t == 2026 and rng.random() < 0.3:
                hilang = True
            if not hilang:
                baris["skdr"].append([kode, t, m, poisson(rng, dasar * fs * fx)])
            # --- Sentinel ILI/SARI
            if kode in SENTINEL and rng.random() > 0.02:
                ili = poisson(rng, 0.22 * dasar * fs * fx)
                sari = poisson(rng, 0.06 * dasar * fs * (1 + (fx - 1) * 1.2))
                spes = min(ili + sari, poisson(rng, 0.5 * (ili + sari)) + 1)
                pos_rate = 0.08 + 0.10 * (fs - 1) / 0.35 * 0.5 + (0.25 if fx > 1.3 else 0)
                pos = min(spes, poisson(rng, max(0.0, pos_rate) * spes))
                baris["sentinel_ili_sari"].append([kode, t, m, ili, sari, spes, pos])
            # --- iSIKHNAS (zero-reporting mingguan)
            if rng.random() > 0.05:
                for sp in ["unggas"] + (["babi"] if kode in BABI else []):
                    sakit = poisson(rng, 3 if sp == "unggas" else 1)
                    mati = rng.randint(5, 25) if rng.random() < 0.0015 else 0
                    sampel, lab = "", ""
                    if sp == "unggas" and ((t == 2026 and kode == "3201" and m == 36) or (t == 2025 and kode == "3604" and m == 4)):
                        sakit, mati, sampel, lab = 620, 450, 10, 6
                    elif mati:
                        sampel, lab = 3, 0
                    baris["isikhnas"].append([kode, t, m, sp, sakit, mati, sampel, lab])
            # --- SEHATSATLI (satwa liar, pelaporan tidak rutin)
            if kode in SATWA and rng.random() < 0.5:
                mati = rng.randint(1, 4) if rng.random() < 0.002 else 0
                sakit = poisson(rng, 0.5)
                sampel, lab = "", ""
                if t == 2026 and kode == "3602" and m == 33:
                    sakit, mati, sampel, lab = 40, 35, 8, 2
                baris["sehatsatli"].append([kode, t, m, "satwa_liar", sakit, mati, sampel, lab])
            # --- CHIRPS (curah hujan mingguan, mm)
            mean_hujan = f_hujan * (65 + 50 * math.cos(2 * math.pi * (m - 3) / 52))
            hujan = rng.gammavariate(4, mean_hujan / 4)
            if t == 2026 and kode in ("3201", "3271", "3276") and 37 <= m <= 39:
                hujan = mean_hujan * 2.8   # anomali yang ditanam (deterministik)
            if t == 2026 and kode == "3215" and 40 <= m <= 41:
                hujan = mean_hujan * 3.0
            baris["chirps"].append([kode, t, m, round(hujan, 1)])
            # --- ERA5 (suhu rata-rata 2 m, °C)
            suhu = suhu0 + 0.6 * math.cos(2 * math.pi * (m - 42) / 52) + rng.gauss(0, 0.35)
            baris["era5"].append([kode, t, m, round(suhu, 2)])

    # SIZE: laporan sporadis (berbasis kejadian)
    for kode, t, m, n in [("3201", 2026, 37, 2), ("3201", 2026, 38, 3), ("3604", 2025, 5, 1)]:
        if (t, m) <= akhir:
            baris["size"].append([kode, t, m, n, n, 1 if n > 1 else 0])

    keluaran = {}
    for kode, rows in baris.items():
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\n")
        w.writerow(header_template(kode))
        w.writerows(rows)
        keluaran[kode] = (f"{LABEL}_{kode}_{TAHUN_AWAL}-{akhir[0]}W{akhir[1]:02d}.csv", buf.getvalue())
    return keluaran


def contoh_bermasalah(akhir=None):
    """CSV SKDR minggu terbaru dengan kesalahan sengaja, untuk demo laporan validasi."""
    akhir = akhir or minggu_terakhir_lengkap()
    t, m = akhir
    rows = [
        ["3201", t, m, 131],            # lolos (tapi menimpa data lama -> peringatan)
        ["32.73", t, m, 140],           # format kode dengan titik -> dinormalisasi
        ["3299", t, m, 40],             # kode tidak dikenal -> ditolak
        ["3204", t, 54, 80],            # minggu di luar rentang -> ditolak
        ["3204", t + 1, 2, 80],         # minggu masa depan -> ditolak
        ["3275", t, m, -5],             # negatif -> ditolak
        ["3216", t, m, "dua puluh"],    # bukan angka -> ditolak
        ["3214", t, m, 900],            # lonjakan >= 10x -> peringatan
        ["3277", t, m, 41],             # lolos
        ["3277", t, m, 44],             # duplikat -> ditolak
        ["3601", t, m, 0],              # Pandeglang kembali melapor (nol kasus yang dilaporkan != tidak melapor)
    ]
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header_template("skdr"))
    w.writerows(rows)
    return f"{LABEL}_skdr_unggahan_bermasalah_{t}W{m:02d}.csv", buf.getvalue()


# ---------------------------------------------------------------------------------------------
# Contoh file "berantakan" untuk demo unggahan format bebas (semua SINTETIS)
# ---------------------------------------------------------------------------------------------
def _baca_skdr(csv_teks):
    data = {}
    for r in list(csv.reader(io.StringIO(csv_teks)))[1:]:
        data[(r[0], int(r[1]), int(r[2]))] = int(r[3])
    return data


def _minggu_mundur(akhir, n):
    o = date.fromisocalendar(*akhir, 1).toordinal()
    return [tuple(date.fromordinal(o - 7 * k).isocalendar()[:2]) for k in range(n - 1, -1, -1)]


def contoh_berantakan(akhir=None, seed=7):
    """Kembalikan {nama_file: bytes}: Excel SKDR berjudul + header gabungan, CSV iSIKHNAS per laporan,
    CSV tabel lebar mingguan."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font

    rng = random.Random(seed)
    akhir = akhir or minggu_terakhir_lengkap()
    skdr = _baca_skdr(generate(akhir)["skdr"][1])
    keluar = {}

    # 1) Excel SKDR: 2 sheet, judul, header 2 tingkat (sel gabungan), nama wilayah digabung vertikal, baris TOTAL
    wb = Workbook()
    ws0 = wb.active
    ws0.title = "Petunjuk"
    for i, t in enumerate(["Petunjuk pengisian rekap mingguan", "1. Isi jumlah kasus per minggu epidemiologi.",
                           "2. Jangan mengubah susunan kolom.", "DATA CONTOH SINTETIS - bukan data nyata."], 1):
        ws0.cell(i, 1, t)
    ws = wb.create_sheet("Rekap SKDR")
    minggu = _minggu_mundur(akhir, 4)
    ws.merge_cells("A1:H1")
    ws["A1"] = f"REKAPITULASI MINGGUAN SKDR KAB/KOTA - TAHUN {minggu[-1][0]}"
    ws["A1"].font = Font(bold=True, size=13)
    ws.merge_cells("A2:H2")
    ws["A2"] = "DATA CONTOH SINTETIS (bukan data nyata) - untuk uji unggahan format bebas"
    for rng_ in ("A4:A5", "B4:B5", "C4:C5", "D4:D5", "H4:H5"):
        ws.merge_cells(rng_)
    ws.merge_cells("E4:G4")
    for col, t in zip("ABCDEH", ["No", "Kabupaten/Kota", "Tahun", "Minggu Ke-", "Jumlah Kasus", "Keterangan"]):
        ws[f"{col}4"] = t
    ws["E5"], ws["F5"], ws["G5"] = "ILI", "Pneumonia", "Diare Akut"
    for c in ws[4] + ws[5]:
        c.font = Font(bold=True)
        c.alignment = Alignment(horizontal="center", vertical="center")
    nama = [("3201", "Kab. Bogor"), ("3271", "KOTA BOGOR"), ("3202", "Kabupaten Sukabumi"), ("3203", "Kab Cianjur"),
            ("3273", "Kota Bandung"), ("3216", "Bekasi"), ("3276", "Kota Depok"), ("3603", "Kab. Tanggerang"),
            ("3602", "Lebak"), ("3604", "Serang (Kab)"), ("3205", "Kab. Garut")]
    r = 6
    awal_data = r
    for no, (kode, label) in enumerate(nama, 1):
        r0 = r
        for t, m in minggu:
            ili = skdr.get((kode, t, m), rng.randint(40, 90))
            ws.cell(r, 4, m)
            ws.cell(r, 5, ili)
            ws.cell(r, 6, rng.randint(0, 12))
            ws.cell(r, 7, rng.randint(5, 40))
            r += 1
        ws.cell(r0, 1, no)
        ws.cell(r0, 2, label)
        ws.merge_cells(start_row=r0, start_column=1, end_row=r - 1, end_column=1)
        ws.merge_cells(start_row=r0, start_column=2, end_row=r - 1, end_column=2)
    ws.cell(awal_data, 3, minggu[-1][0])
    ws.merge_cells(start_row=awal_data, start_column=3, end_row=r - 1, end_column=3)
    ws.cell(r, 2, "TOTAL")
    ws.cell(r, 5, f"=SUM(E{awal_data}:E{r - 1})")
    ws.cell(r + 2, 1, "Sumber: SKDR (DATA CONTOH SINTETIS, bukan data nyata). Dicetak otomatis.")
    ws.column_dimensions["B"].width = 22
    buf = io.BytesIO()
    wb.save(buf)
    keluar[f"{LABEL}_SKDR_rekap_mingguan_berantakan_{akhir[0]}W{akhir[1]:02d}.xlsx"] = buf.getvalue()

    # 2) CSV iSIKHNAS per laporan (format panjang), ejaan nama bervariasi, tanggal campuran
    minggu6 = _minggu_mundur(akhir, 6)
    ejaan = {"3201": ["KABUPATEN BOGOR", "Bogor (Kab)", "Kab. Bogor"], "3271": ["Kota Bogor", "BOGOR (KOTA)"],
             "3202": ["SUKABUMI KAB.", "Kab Sukabumi"], "3203": ["Cianjoer", "Kab. Cianjur"],
             "3215": ["Kab Karawang", "KARAWANG"], "3602": ["Kab. Lebak", "LEBAK"], "3216": ["Kab. Bekasi"]}
    bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
             "November", "Desember"]
    rows = []
    nid = 1000
    for t, m in minggu6:
        for kode, varian in ejaan.items():
            for _ in range(rng.randint(0, 2)):
                rows.append((t, m, kode, rng.choice(varian), rng.choice(["Ayam buras", "Itik", "Ayam ras pedaging"]),
                             rng.randint(1, 8), 0, "", ""))
    t0, m0 = minggu6[0]
    for _ in range(5):  # klaster kematian unggas Kab. Bogor (minggu pertama jendela)
        rows.append((t0, m0, "3201", rng.choice(ejaan["3201"]), "Ayam buras", rng.randint(90, 140), rng.randint(70, 110),
                     "Suspek AI", rng.choice(["Positif H5", "Positif H5", "Negatif"])))
    t3, m3 = minggu6[3]
    rows.append((t3, m3, "3602", "LEBAK", "Kelelawar buah", 6, 5, "Kematian satwa", "Belum ada"))
    rng.shuffle(rows)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["ID Laporan", "Tgl Laporan", "Kabupaten", "Kecamatan", "Jenis Hewan", "Jml Sakit", "Jml Mati",
                "Diagnosa Sementara", "Hasil Lab", "Kode Pelapor"])
    for t, m, kode, label, sp, sakit, mati, dx, lab in rows:
        d = date.fromisocalendar(t, m, rng.randint(1, 7))
        fmt = rng.choice([f"{d.day} {bulan[d.month - 1]} {d.year}", d.strftime("%d/%m/%Y"), d.isoformat(),
                          f"{d.day:02d}-{bulan[d.month - 1][:3]}-{d.year}"])
        nid += 1
        w.writerow([f"LAP-{nid}", fmt, label, rng.choice(["Cibinong", "Ciawi", "Cisarua", "Jonggol", "Leuwiliang"]),
                    sp, sakit, mati, dx, lab, f"PLP-{rng.randint(100, 999)}"])
    keluar[f"{LABEL}_iSIKHNAS_laporan_per_kejadian_{akhir[0]}W{akhir[1]:02d}.csv"] = buf.getvalue().encode("utf-8")

    # 3) CSV tabel lebar: minggu sebagai kolom (titik-koma), baris Jumlah, kolom Total
    minggu12 = [x for x in _minggu_mundur(akhir, 12) if x[0] == akhir[0]]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow([f"Rekap kasus ILI mingguan per kab/kota Tahun {akhir[0]} - DATA CONTOH SINTETIS"])
    w.writerow([])
    w.writerow([""] + [f"M{m}" for _, m in minggu12] + ["Total"])  # kolom wilayah tanpa judul (umum di rekap)
    total = [0] * len(minggu12)
    for kode, label in sorted(PROFIL.items()):
        from .format_bebas.wilayah import nama_lengkap
        nilai = [skdr.get((kode, t, m), "") for t, m in minggu12]
        for i, v in enumerate(nilai):
            total[i] += v or 0
        w.writerow([nama_lengkap(kode)] + nilai + [sum(v for v in nilai if v != "")])
    w.writerow(["Jumlah"] + total + [sum(total)])
    keluar[f"{LABEL}_ILI_tabel_lebar_mingguan_{akhir[0]}W{akhir[1]:02d}.csv"] = buf.getvalue().encode("utf-8")
    return keluar
