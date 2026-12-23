"""Protokol dan daftar metode prakiraan (satu-satunya tempat definisinya; dibaca oleh kode uji dan halaman Metode).

Prakiraan BUKAN sinyal dan tidak ikut skor. Semua tampilan wajib berlabel Eksperimental.
Pilihan di bawah ditetapkan SEBELUM melihat hasil uji; mengubahnya berarti mengubah versi protokol.
"""
VERSI_PROTOKOL = "1.3"
RIWAYAT_PROTOKOL = [
    ("1.0", "Syarat awal: model kandidat harus mengalahkan pembanding naif (nilai terakhir)."),
    ("1.1", "Diperketat setelah uji pertama pada ILI nasional menunjukkan SES lolos hanya karena mengalahkan naif, padahal pembanding naif "
            "musiman lebih baik: kandidat kini harus mengalahkan SEMUA pembanding (terhadap pembanding yang terberat). Perubahan ini "
            "dibuat setelah melihat hasil uji pertama dan dicatat di sini."),
    ("1.2", "Menambah kandidat reg_harmonik (regresi harmonik 2 pasang sin/cos dengan galat AR(1); jendela latih 156 minggu; masa pandemi "
            "2020-W10 sampai 2021-W52 dikecualikan dari pencocokan). Syarat tampil tidak diubah. Catatan: menambah kandidat menambah peluang "
            "ada yang lolos karena kebetulan (perbandingan ganda), jadi kelolosan dengan margin tipis perlu dibaca hati-hati. Aturan tampilan: bila "
            "beberapa model lolos pada satu sasaran, dipakai yang WIS ujinya terkecil."),
    ("1.3", "Menambah horizon panjang 8, 12, dan 26 minggu. Syarat ditetapkan SEBELUM hasilnya dilihat: tiap horizon panjang dinilai sendiri dan harus mengalahkan pembanding "
            "terberat dengan margin lebih ketat (WIS relatif < 0,95, bukan < 1), cakupan interval 80% pada horizon itu 0,65 sampai 0,95, dan sedikitnya 15 pasangan uji. "
            "Horizon yang tidak lolos tidak ditampilkan. Catatan: lebih banyak horizon berarti lebih banyak uji, sehingga peluang lolos kebetulan bertambah; margin 0,95 "
            "dimaksudkan menahannya, bukan menghapusnya."),
]

# Parameter regresi harmonik (ditetapkan sebelum model dijalankan)
HARMONIK_PASANG = 2
HARMONIK_JENDELA_LATIH = 156                     # minggu
HARMONIK_MIN_TITIK = 104                         # titik latih minimal setelah pengecualian
PERIODE_TAHUN_MINGGU = 52.1775                   # minggu per tahun rata-rata
TAHUN_LUAR_BIASA = [("2020-03-02", "2021-12-27")]   # Senin awal dan akhir; amatan di rentang ini tidak dipakai mencocokkan regresi

KUANTIL = (0.1, 0.25, 0.5, 0.75, 0.9)           # interval 80% (0,1-0,9) dan 50% (0,25-0,75), serta median
HORIZON_PENDEK = (1, 2, 3, 4)                     # minggu ke depan; dinilai sebagai satu kelompok pada horizon 1 dan 4
HORIZON_PANJANG = (8, 12, 26)                    # dinilai sendiri-sendiri, syarat lebih ketat
HORIZON = HORIZON_PENDEK + HORIZON_PANJANG
UJI_ASAL_TERAKHIR_MINGGU = 104                   # asal uji: 2 tahun data terakhir
UJI_LANGKAH_MINGGU = 2                           # asal uji tiap 2 minggu
MIN_RIWAYAT_LATIH = 26                           # titik amatan minimal untuk melatih (model musiman butuh lebih: lihat metode)
MIN_GALAT_INTERVAL = 20                          # galat historis minimal untuk membentuk interval
JENDELA_GALAT = 104                              # galat historis dipakai maksimal sejumlah ini asal terakhir

# Syarat sebuah model KANDIDAT boleh ditampilkan (pembanding tidak ditampilkan sebagai prakiraan)
SYARAT = {
    "min_pasangan": 30,                          # pasangan (asal, horizon) yang dinilai
    "wis_relatif_maks": 1.0,                     # WIS model / WIS pembanding TERBERAT (terbaik), pada horizon 1 dan 4, harus < ini
    "cakupan80_min": 0.65, "cakupan80_maks": 0.95,   # cakupan interval 80% (nominal 0,80) harus masuk rentang ini
    "wis_relatif_maks_panjang": 0.95,            # horizon panjang: margin lebih ketat
    "min_pasangan_horizon": 15,                  # pasangan uji minimal per horizon panjang
}


METODE = [
    {"kode": "naif", "peran": "pembanding", "nama": "Naif (nilai terakhir)",
     "deskripsi": "Prakiraan seluruh minggu ke depan = nilai amatan terakhir. Interval dari sebaran galat historisnya sendiri.",
     "asumsi": "Tidak ada perubahan; deret berubah pelan.",
     "keterbatasan": "Tidak menangkap musim atau tren. Dipakai sebagai patokan: model lain harus mengalahkannya.",
     "rujukan": ["hyndman2021"]},
    {"kode": "musiman_naif", "peran": "pembanding", "nama": "Naif musiman (minggu yang sama tahun lalu)",
     "deskripsi": "Prakiraan = rata-rata 3 minggu di sekitar minggu sasaran pada tahun sebelumnya.",
     "asumsi": "Pola musim berulang dengan tinggi serupa tiap tahun.",
     "keterbatasan": "Butuh data setahun penuh; rapuh terhadap tahun luar biasa (mis. pandemi). Tahun 53 minggu bergeser sampai satu minggu.",
     "rujukan": ["hyndman2021"]},
    {"kode": "rata4", "peran": "pembanding", "nama": "Rata-rata 4 minggu terakhir",
     "deskripsi": "Prakiraan = rata-rata amatan 4 minggu terakhir (skala log).",
     "asumsi": "Deret berfluktuasi acak di sekitar aras yang berubah pelan.",
     "keterbatasan": "Tidak menangkap musim atau tren.",
     "rujukan": ["hyndman2021"]},
    {"kode": "ses", "peran": "kandidat", "nama": "Pemulusan eksponensial sederhana (skala log)",
     "deskripsi": "Aras dipulihkan dengan pemulusan eksponensial pada log(1+nilai); alpha dipilih dari kisi {0,2; 0,4; 0,6; 0,8} yang meminimalkan galat satu langkah. Prakiraan datar.",
     "asumsi": "Tidak ada musim; aras berubah pelan.",
     "keterbatasan": "Implementasi sendiri yang DISEDERHANAKAN, bukan implementasi penuh keluarga ETS. Interval empiris dari galat historis, bukan dari model peluang.",
     "rujukan": ["hyndman2021"]},
    {"kode": "reg_harmonik", "peran": "kandidat", "nama": "Regresi harmonik + galat AR(1)",
     "deskripsi": ("Log(1+nilai) dicocokkan dengan konstanta dan 2 pasang sin/cos berperiode tahunan (OLS) pada 156 minggu terakhir, tanpa masa "
                   "pandemi 2020-W10 sampai 2021-W52. Selisih (residu) pada minggu asal diluruhkan dengan koefisien AR(1) yang diperkirakan "
                   "dari residu: prakiraan = pola musim + rho^h x residu terakhir."),
     "asumsi": "Pola tahunan berbentuk halus dan stabil; penyimpangan dari pola itu meluruh geometris.",
     "keterbatasan": "Tanpa tren. Tahun luar biasa lain di luar jendela pengecualian tetap memengaruhi pencocokan. Implementasi OLS sendiri yang disederhanakan; "
                     "interval empiris dari galat historis. Butuh sedikitnya 104 titik latih di luar masa pengecualian.",
     "rujukan": ["hyndman2021"]},
    {"kode": "ses_musiman", "peran": "kandidat", "nama": "Pemulusan eksponensial + perubahan musiman historis",
     "deskripsi": "Aras SES (skala log) ditambah rata-rata perubahan log pada rentang minggu yang sama di sampai 3 tahun sebelumnya.",
     "asumsi": "Perubahan musiman dari minggu ke minggu serupa tiap tahun.",
     "keterbatasan": "Rancangan sendiri yang disederhanakan; butuh sedikitnya 1 tahun riwayat. Tahun luar biasa (2020-2021) memengaruhi estimasi musim. Interval empiris.",
     "rujukan": ["hyndman2021", "reich2019"]},
]

# Sasaran uji: (sumber, tingkat, indikator) -> label. Provinsi diuji per kode provinsi.
SASARAN = [
    {"kode": "nasional_ili", "label": "ILI nasional (WHO FluID, kasus/minggu)", "sumber": "who_fluid", "tingkat": "nasional",
     "indikator": "ili_kasus", "kode_wilayah": ["IDN"]},
    {"kode": "nasional_sari", "label": "SARI nasional (WHO FluID, kasus/minggu)", "sumber": "who_fluid", "tingkat": "nasional",
     "indikator": "sari_kasus", "kode_wilayah": ["IDN"]},
    {"kode": "provinsi_ili", "label": "ILI provinsi (SKDR, kasus/minggu)", "sumber": "skdr_pdf", "tingkat": "provinsi",
     "indikator": "skdr_ili", "kode_wilayah": None},
    {"kode": "provinsi_pneumonia", "label": "Pneumonia provinsi (SKDR, kasus/minggu)", "sumber": "skdr_pdf", "tingkat": "provinsi",
     "indikator": "skdr_pneumonia", "kode_wilayah": None},
]


def metode(kode):
    return next(m for m in METODE if m["kode"] == kode)


def kandidat():
    return [m["kode"] for m in METODE if m["peran"] == "kandidat"]
