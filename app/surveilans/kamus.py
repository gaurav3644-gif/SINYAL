"""Kamus indikator dan glosarium: apa yang dimaksud "sinyal" untuk SETIAP indikator, dan apa yang BUKAN artinya.

Seluruh entri berstatus DRAF (belum matang): pengertian operasional ini belum ditinjau epidemiolog, dokter hewan, atau ahli lingkungan.
Bagian "terbuka" memuat pertanyaan yang harus diputuskan sebelum pengertian itu dianggap matang. Kode aturan merujuk ke aturan.py.
"""
DRAF = "draf"

# --- glosarium: istilah yang sengaja dibedakan (definisi alert mengikuti Pedoman SKDR; lihat aturan.DEFINISI_SINYAL)
GLOSARIUM = [
    ("Indikator", "Ukuran yang dipantau pada satu kab/kota per minggu ISO, mis. kasus ILI sentinel atau curah hujan."),
    ("Nilai ambang batas", "Batas yang menentukan kapan sebuah indikator disebut menyimpang. Tiap penyakit punya ambang berbeda; sumbernya harus jelas."),
    ("Sinyal kewaspadaan (alert)", "Sinyal yang muncul bila jumlah kasus melebihi nilai ambang batas yang ditetapkan rujukan resmi (Pedoman SKDR). "
                                   "Wajib diverifikasi kebenaran datanya. Belum berarti KLB."),
    ("Indikasi kriteria KLB", "Data agregat memenuhi salah satu kriteria penetapan KLB (Permenkes 1501/2010), mis. naik tiga periode berturut-turut. "
                              "Wajib diverifikasi. Bukan penetapan KLB."),
    ("Sinyal statistik SINYAL", "Indikator melewati aturan rancangan SINYAL (mis. di atas baseline musiman). Eksperimental: belum disebut alert karena "
                                "ambangnya belum bersumber rujukan resmi."),
    ("Sinyal penyerta", "Anomali faktor pendorong (hujan, suhu). Bukan kasus; dipakai untuk menafsirkan sinyal lain."),
    ("Sektor bersinyal", "Sektor (manusia, hewan, lingkungan) yang punya sedikitnya satu sinyal (jenis apa pun) pada kab/kota dan minggu itu. "
                         "Menggantikan istilah \"skor\": 0 sampai 3 sektor bersinyal."),
    ("Temuan lintas sektor", "Kab/kota dan minggu dengan dua sektor bersinyal atau lebih; inilah yang ditinjau di Tinjauan temuan."),
    ("Sinyal dan temuan", "Dua istilah berbeda. SINYAL: satu indikator melewati satu aturan (kode M1, H2, dst.), jadi bersifat per indikator. "
                          "TEMUAN: satu kab/kota pada satu minggu dengan dua sektor bersinyal atau lebih. Temuan ditinjau di halaman Tinjauan temuan "
                          "(tab Minggu ini untuk rapat, tab Semua minggu untuk riwayat)."),
    ("Verifikasi", "Pemeriksaan oleh penyelenggara surveilans apakah sinyal benar (data dan kejadian), dengan hasil: benar atau tidak benar."),
    ("Respons", "Hasil verifikasi dan validasi data, upaya yang dilakukan (penyelidikan epidemiologi dan hasilnya), dan rencana tindak lanjut bila benar."),
    ("Tidak ada data", "Sektor tidak melaporkan pada minggu itu. BUKAN berarti aman dan bukan nol kasus."),
]

# --- kamus indikator
KAMUS = [
    {"sektor": "manusia", "indikator": "Kasus ILI sentinel Puskesmas", "satuan": "kasus per minggu (jumlah dari lokasi sentinel di kab/kota itu)",
     "sumber": "Situs Surveilans ILI-SARI (Kemenkes), tab WEEKLY per lokasi", "aturan": ["M1", "M2", "M4"],
     "sinyal": "Kasus ILI minggu itu melebihi baseline musiman wilayahnya (M1), atau kenaikan di atas rata-rata 4 minggu bila riwayat kurang (M2), "
               "atau naik 3 minggu berturut-turut (M4), dengan sedikitnya 5 kasus.",
     "bukan": "Bukan jumlah kasus ILI seluruh kab/kota: hanya lokasi sentinel. Bukan bukti KLB atau penularan lokal.",
     "terbuka": ["Apakah ambang rata-rata + 2 SD pantas untuk ILI, dan berapa kasus minimum yang wajar?",
                 "Bagaimana memperlakukan perubahan jumlah lokasi sentinel yang melapor?"]},
    {"sektor": "manusia", "indikator": "Kasus SARI sentinel rumah sakit", "satuan": "kasus per minggu (jumlah dari rumah sakit sentinel di kab/kota itu)",
     "sumber": "Situs Surveilans ILI-SARI (Kemenkes), tab WEEKLY per lokasi", "aturan": ["M1", "M2", "M3", "M4"],
     "sinyal": "Seperti ILI, ditambah kenaikan dua kali lipat atau lebih dari minggu sebelumnya (M3, adaptasi aturan SKDR untuk pneumonia).",
     "bukan": "Bukan semua SARI di kab/kota; satu rumah sakit sentinel bisa mendominasi angka. Definisi kasus SARI sentinel tidak sama dengan pneumonia SKDR.",
     "terbuka": ["Apakah aturan 2× untuk SARI pantas dipakai pada angka kecil?", "Perlukah SARI dan ILI dipisah atau digabung menjadi satu sinyal pernapasan?"]},
    {"sektor": "manusia", "indikator": "Spesimen diperiksa dan influenza positif; positivitas nasional (FluNet)", "satuan": "spesimen per minggu; persen positif nasional",
     "sumber": "Sentinel (spesimen); WHO FluNet (nasional)", "aturan": [],
     "sinyal": "TIDAK memicu sinyal sektor manusia. Ditampilkan sebagai konteks (positivitas nasional di atas baseline hanya dicatat pada temuan).",
     "bukan": "Bukan indikator yang dinilai per kab/kota.",
     "terbuka": ["Apakah positivitas lokal dari sentinel perlu menjadi indikator tersendiri bila spesimennya cukup?"]},
    {"sektor": "hewan", "indikator": "Hewan mati mendadak (laporan mingguan)", "satuan": "ekor per minggu per spesies",
     "sumber": "Unggahan data hewan (CSV)", "aturan": ["H1"],
     "sinyal": "Ada laporan hewan mati mendadak (sedikitnya 1) di kab/kota itu atau kab/kota tetangganya dalam ±2 minggu. SINYAL STATISTIK: ambang jumlah kematian tidak ada dalam rujukan.",
     "bukan": "Bukan alert dan bukan konfirmasi penyakit tertentu. Satu kematian sudah memicu, sehingga mudah terpicu oleh sebab biasa.",
     "terbuka": ["Berapa jumlah atau proporsi kematian yang pantas menjadi ambang, per spesies?", "Apakah wilayah tetangga perlu ikut dihitung?"]},
    {"sektor": "hewan", "indikator": "Lab positif (penyakit relevan, bawaan HPAI)", "satuan": "sampel positif per minggu",
     "sumber": "Unggahan data hewan (CSV), kolom penyakit terisi", "aturan": ["H3"],
     "sinyal": "Ada hasil lab positif untuk penyakit relevan (HPAI) di kab/kota itu atau tetangganya dalam ±2 minggu. Dasar: definisi kejadian HPAI menurut WOAH (isolasi virus atau "
               "RNA spesifik pada satu sampel atau lebih) dan kewajiban melaporkan deteksi walau tanpa gejala.",
     "bukan": "Bukan konfirmasi KLB atau wabah. Lab positif tanpa nama penyakit tidak masuk sini (menjadi sinyal statistik H1).",
     "terbuka": ["Penyakit mana selain HPAI yang boleh menyalakan sinyal?", "Apakah aturan tetangga pantas, mengingat WOAH menilai kejadian per zona yang ditetapkan otoritas veteriner?"]},
    {"sektor": "hewan", "indikator": "Kejadian penyakit hewan terkonfirmasi bulanan (Sitrep PKH)", "satuan": "kejadian dan kasus per bulan per kab/kota",
     "sumber": "Sitrep Ditjen PKH (iSIKHNAS)", "aturan": ["H2"],
     "sinyal": "Ada kejadian terkonfirmasi penyakit yang diatur sebagai relevan (bawaan HPAI) pada bulan itu; semua minggu ISO yang beririsan dengan bulan itu bersinyal. "
               "Dasar: kejadian HPAI didefinisikan oleh konfirmasi laboratorium (WOAH Terrestrial Code Art. 10.4.1).",
     "bukan": "Bukan kejadian mingguan: tanggal pastinya tidak diketahui. Bukan penetapan wabah. Penyakit lain (PMK, SE, rabies, dll) hanya ditampilkan sebagai informasi.",
     "terbuka": ["Penyakit mana saja yang relevan bagi One Health?", "Bagaimana menyelaraskan resolusi bulanan dengan sinyal mingguan manusia?"]},
    {"sektor": "lingkungan", "indikator": "Curah hujan mingguan", "satuan": "mm per minggu",
     "sumber": "CHIRPS, NASA POWER (ERA5 disimpan tetapi tidak dinilai)", "aturan": ["L1"],
     "sinyal": "Curah hujan menyimpang lebih dari 1,5 SD dari riwayat wilayah itu sendiri pada minggu yang sama (di atas atau di bawah normal).",
     "bukan": "Bukan penyebab penyakit dan tidak spesifik penyakit; anomali kering maupun basah sama-sama menyalakan sinyal.",
     "terbuka": ["Apakah arah (basah atau kering) perlu dibedakan menurut penyakit?", "Apakah perlu jeda waktu (lag) antara hujan dan kasus?"]},
    {"sektor": "lingkungan", "indikator": "Suhu rata-rata mingguan", "satuan": "°C",
     "sumber": "NASA POWER", "aturan": ["L1"],
     "sinyal": "Suhu menyimpang lebih dari 1,5 SD dari riwayat wilayah itu pada minggu yang sama.",
     "bukan": "Bukan gelombang panas yang didefinisikan secara resmi.",
     "terbuka": ["Adakah ambang BMKG atau kesehatan yang lebih tepat daripada simpangan baku?"]},
    {"sektor": "lingkungan", "indikator": "Titik panas (FIRMS), PM2.5, penduduk", "satuan": "titik per minggu; µg/m³; jiwa",
     "sumber": "NASA FIRMS, OpenAQ dan CAMS, BPS dan WorldPop", "aturan": [],
     "sinyal": "TIDAK memicu sinyal. Konteks untuk menafsirkan temuan (asap, kepadatan penduduk).",
     "bukan": "Tidak ikut menghitung sektor bersinyal.",
     "terbuka": ["Apakah asap karhutla layak menjadi indikator lingkungan yang bersinyal?"]},
]


def semua_kode_aturan_dikamus():
    return {k for e in KAMUS for k in e["aturan"]}
