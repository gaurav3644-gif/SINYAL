"""Daftar aturan sinyal beserta sumbernya (satu-satunya tempat definisi operasional dicatat).

Setiap aturan punya STATUS yang menyatakan dari mana definisinya berasal:
  resmi      dikutip dari dokumen resmi (sumber dan lokasinya dicantumkan)
  adaptasi   aturan resmi yang diterapkan pada data yang bukan data asal aturan itu
  rancangan  rancangan SINYAL sendiri; BUKAN kriteria Kemenkes/WHO dan belum ditinjau pakar

Kode aturan (mis. M1) ditempel pada alasan setiap sinyal dan menjadi jangkar di halaman Metode.
Nilai parameter dibaca dari triangulasi.py agar tabel di halaman Metode selalu sama dengan perhitungan.
"""
RESMI, ADAPTASI, RANCANGAN = "resmi", "adaptasi", "rancangan"
LABEL_STATUS = {RESMI: "Resmi", ADAPTASI: "Adaptasi", RANCANGAN: "Rancangan SINYAL"}

PEDOMAN_SKDR = "Kemenkes RI, Buku Pedoman SKDR Penyakit Potensial KLB atau Wabah"
WOAH = "OIE/WOAH Terrestrial Animal Health Code (berkas diunduh dari woah.org; edisi tertera 10/08/2022, perlu dicek edisi terbaru), Bab 1.1 dan Bab 10.4"
PERMENKES_1501 = "Permenkes No. 1501/MENKES/PER/X/2010 (kriteria KLB, dikutip dalam Pedoman SKDR, butir 8 Kriteria KLB)"

# ---- DEFINISI OPERASIONAL SINYAL KEWASPADAAN (dari rujukan; parafrase, bukan kutipan panjang)
# Sumber: Pedoman SKDR (berkas diterima dari pengguna), bab Indikator SKDR butir 3 "Sinyal/alert yang direspon"; bab Verifikasi dan
# Kewaspadaan Dini dan Respons Unit Surveilans Kab/Kota; Lampiran 3; kriteria KLB mengutip Permenkes No. 1501/2010.
JENIS_SINYAL = {
    "kewaspadaan": ("Sinyal kewaspadaan (alert)",
                    "Ambang batasnya ditetapkan rujukan resmi (Pedoman SKDR Lampiran 3). Wajib diverifikasi."),
    "indikasi_klb": ("Indikasi kriteria rujukan",
                     "Memenuhi salah satu kriteria dari rujukan (kriteria KLB Permenkes 1501/2010; definisi kejadian dan kewajiban melaporkan menurut WOAH) pada data agregat. "
                     "Wajib diverifikasi; BUKAN penetapan KLB atau konfirmasi."),
    "statistik": ("Sinyal statistik SINYAL (eksperimental)",
                  "Ambang berasal dari rancangan SINYAL, bukan rujukan resmi. Layak dilihat dan diverifikasi, tetapi BELUM disebut alert."),
    "penyerta": ("Sinyal penyerta (pendorong)",
                 "Anomali faktor pendorong (iklim). Bukan penyakit dan tidak diverifikasi sebagai kasus; dipakai untuk menafsirkan sinyal lain."),
}

DEFINISI_SINYAL = {
    "definisi": ("Sinyal kewaspadaan (alert) adalah sinyal yang muncul dalam sistem ketika jumlah kasus suatu penyakit atau sindrom melebihi "
                 "nilai ambang batas yang ditetapkan untuk penyakit itu. Setiap penyakit memiliki ambang yang berbeda."),
    "bukan": "Alert belum tentu berarti wilayah itu mengalami KLB atau wabah; ia hanya menandai bahwa angka melewati ambang.",
    "wajib": "Setiap alert wajib diverifikasi oleh penyelenggara surveilans untuk memastikan kebenaran datanya.",
    "respons": ("Respons terhadap alert berupa (a) hasil verifikasi alert dan validasi data dan (b) upaya yang telah dilakukan "
                "(penyelidikan epidemiologi dan hasilnya) serta rencana tindak lanjut bila verifikasi menemukan kasus."),
    "indikator": ("Pedoman SKDR menjadikan respons alert sebagai indikator kinerja: persentase kab/kota yang merespons peringatan dini minimal 80% "
                  "(target RPJMN 2020-2024), dengan respons yang dikehendaki dalam 24 jam."),
    "klb": ("KLB: timbulnya atau meningkatnya kejadian kesakitan dan atau kematian yang bermakna secara epidemiologis pada suatu daerah dalam "
            "kurun waktu tertentu, dan dapat menjurus pada wabah (Permenkes 1501/2010)."),
    "sumber": f"{PEDOMAN_SKDR}: bab Indikator SKDR butir 3; bab Verifikasi; bab Kewaspadaan Dini dan Respons Unit Surveilans Kab/Kota; "
              f"Lampiran 3. Definisi KLB: {PERMENKES_1501}.",
    "catatan": ("Konsekuensi di SINYAL: istilah 'sinyal kewaspadaan' dipakai hanya untuk aturan yang ambangnya bersumber dari rujukan. Aturan rancangan "
                "SINYAL disebut 'sinyal statistik'. Semuanya tetap wajib diverifikasi sebelum dinyatakan benar."),
}

# ---- kesenjangan rujukan per sektor: apa yang SUDAH bersumber dan dokumen apa yang masih dibutuhkan (agar tidak mengarang)
KESENJANGAN = [
    {"sektor": "Manusia", "bersumber": "M3 (SARI naik 2×, adaptasi Pedoman SKDR Lampiran 3 kode D) dan M4 (3 periode berturut-turut, Permenkes 1501/2010).",
     "belum": "Ambang untuk ILI sentinel (baris ILI Lampiran 3 tidak terbaca ambangnya), tersangka flu burung 1 kasus dan klaster (butuh data kasus individual).",
     "dokumen": "Juknis Surveilans Sentinel ILI-SARI (revisi terbaru); halaman ILI pada Lampiran 3 Pedoman SKDR."},
    {"sektor": "Hewan", "bersumber": "H2 dan H3 (kejadian dan deteksi HPAI terkonfirmasi lab; WOAH Terrestrial Code Art. 10.4.1 dan 1.1.2).",
     "belum": "Ambang kematian mendadak (H1), 'peningkatan tiba-tiba dan tak terduga' (Art. 1.1.3 butir 1e tidak menetapkan angka), penyakit selain HPAI.",
     "dokumen": "Pedoman surveilans HPAI dan zoonosis Ditjen PKH; definisi kasus suspek dan konfirmasi iSIKHNAS."},
    {"sektor": "Lingkungan", "bersumber": "Tidak ada. Tidak ada ambang kewaspadaan penyakit untuk iklim dalam rujukan yang dibaca.",
     "belum": "Anomali hujan dan suhu (L1) hanya sinyal penyerta (konteks), bukan alert.",
     "dokumen": "Klasifikasi anomali iklim resmi (mis. SPI WMO-No. 1090; kriteria cuaca ekstrem BMKG) bila ingin memberi dasar rujukan pada klasifikasi; "
                "hubungan iklim dengan penyakit tertentu perlu rujukan epidemiologi."},
]

# ---- aturan yang SEDANG dipakai menentukan sinyal
ATURAN = [
    {"kode": "M1", "sektor": "manusia", "status": RANCANGAN, "jenis": "statistik",
     "nama": "Di atas baseline musiman wilayah",
     "definisi": lambda t: (f"Kasus ILI atau SARI (per sumber) minggu itu lebih besar dari rata-rata + {t.Z_MANUSIA:g} SD pada minggu yang "
                            f"sama ±{t.JENDELA_MUSIM} minggu di tahun-tahun sebelumnya (maksimal {t.MAKS_TAHUN_HISTORIS} tahun; minimal "
                            f"{t.MIN_TAHUN_HISTORIS} tahun dan {t.MIN_TITIK_HISTORIS} titik), dan sedikitnya {t.MIN_KASUS} kasus."),
     "sumber": "Rancangan SINYAL. Tidak tercantum dalam Pedoman SKDR; pedoman memakai perbandingan dengan periode sebelumnya.",
     "catatan": "Ambang rata-rata + 2 SD belum divalidasi terhadap kejadian nyata dan belum ditinjau epidemiolog."},
    {"kode": "M2", "sektor": "manusia", "status": RANCANGAN, "jenis": "statistik",
     "nama": "Naik di atas rata-rata 4 minggu terakhir",
     "definisi": lambda t: (f"Dipakai bila riwayat musiman belum cukup: kasus minggu itu lebih besar dari {t.FAKTOR_TREN:g} × rata-rata "
                            f"4 minggu sebelumnya (naik lebih dari 50%; butuh 3 dari 4 minggu terisi), dan sedikitnya {t.MIN_KASUS} kasus."),
     "sumber": "Rancangan SINYAL. Mirip dalam semangat dengan 'peningkatan dibanding periode sebelumnya' pada SKDR, tetapi "
               "faktornya 1,5×, bukan 2× seperti Lampiran 3 Pedoman SKDR.",
     "catatan": "Cadangan sementara untuk wilayah yang riwayatnya belum cukup. Dilengkapi aturan M3 dan M4 yang bersumber dari pedoman."},
    {"kode": "M3", "sektor": "manusia", "status": ADAPTASI, "jenis": "kewaspadaan",
     "nama": "SARI naik 2× dari minggu sebelumnya",
     "definisi": lambda t: (f"Kasus SARI sentinel minggu itu sedikitnya 2 kali kasus minggu sebelumnya, dengan minggu sebelumnya terlapor "
                            f"dan lebih dari 0, dan sedikitnya {t.MIN_KASUS} kasus. Hanya SARI (indikator berat); ILI belum dipakai."),
     "sumber": f"{PEDOMAN_SKDR}, Lampiran 3 (Gambar 5), kode D (pneumonia): nilai ambang batas 'peningkatan kasus 2 kali dari periode waktu "
               f"sebelumnya'; periode mingguan = minggu sebelumnya (Permenkes 1501/2010 huruf c).",
     "catatan": "ADAPTASI: aturan resmi untuk pneumonia pada pelaporan SKDR, diterapkan pada SARI sentinel (data berbeda; definisi kasusnya "
                "tidak sama). Angka kecil mudah naik 2×, karena itu ada batas kasus minimum. Dapat dimatikan dengan ATURAN_TAMBAHAN_SKDR=0."},
    {"kode": "M4", "sektor": "manusia", "status": ADAPTASI, "jenis": "indikasi_klb",
     "nama": "Naik 3 minggu berturut-turut",
     "definisi": lambda t: (f"Kasus ILI atau SARI sentinel naik terus selama 3 minggu berturut-turut (empat minggu terlapor, setiap minggu lebih "
                            f"tinggi dari sebelumnya), dan sedikitnya {t.MIN_KASUS} kasus pada minggu terakhir."),
     "sumber": f"{PERMENKES_1501}, huruf b: 'peningkatan kejadian kesakitan terus menerus selama 3 kurun waktu berturut-turut'.",
     "catatan": "ADAPTASI dan lebih lunak daripada aslinya: di Permenkes ini kriteria penetapan KLB; di SINYAL hanya indikasi untuk ditinjau, bukan "
                "penetapan KLB. Dapat dimatikan dengan ATURAN_TAMBAHAN_SKDR=0."},
    {"kode": "H1", "sektor": "hewan", "status": RANCANGAN, "jenis": "statistik",
     "nama": "Kematian mendadak hewan (klinis, belum terkonfirmasi)",
     "definisi": lambda t: (f"Ada laporan hewan mati mendadak (sedikitnya {t.MIN_MATI_MENDADAK}) atau hasil lab positif TANPA penyakit yang disebut, di wilayah itu "
                            f"atau wilayah tetangganya dalam ±{t.JENDELA_HEWAN_MINGGU} minggu."),
     "sumber": "Rancangan SINYAL. Tidak ada ambang jumlah kematian dalam rujukan yang dibaca (WOAH Terrestrial Code; Pedoman SKDR). Kematian mendadak unggas hanya "
               "muncul sebagai faktor paparan pada definisi tersangka flu burung manusia (Pedoman SKDR, Lampiran 3, kode J), bukan sebagai ambang sinyal hewan.",
     "catatan": "Belum terkonfirmasi laboratorium, jadi hanya sinyal statistik. Butuh pedoman surveilans HPAI/zoonosis Ditjen PKH untuk definisi kasus suspek dan ambangnya."},
    {"kode": "H2", "sektor": "hewan", "status": ADAPTASI, "jenis": "indikasi_klb",
     "nama": "Kejadian penyakit hewan terkonfirmasi (Sitrep PKH)",
     "definisi": lambda t: ("Satu kejadian terkonfirmasi penyakit yang diatur sebagai relevan (bawaan HPAI) di kab/kota pada bulan B: semua minggu ISO yang beririsan dengan "
                            f"bulan B bersinyal (ditambah jendela ±{t.JENDELA_HEWAN_MINGGU} minggu). Penyakit lain hanya ditampilkan sebagai informasi."),
     "sumber": f"{WOAH}: Art. 10.4.1 butir 2(b): kejadian (occurrence) infeksi HPAI didefinisikan oleh isolasi dan identifikasi virus atau deteksi RNA virus spesifik pada satu sampel "
               "atau lebih dari unggas; Art. 1.1.2 butir 5: deteksi agen penyakit terdaftar pada hewan dilaporkan walau tanpa gejala klinis. Sitrep Ditjen PKH (iSIKHNAS) sebagai data.",
     "catatan": "ADAPTASI: kejadian 'terkonfirmasi' pada Sitrep diperlakukan setara 'occurrence' WOAH; definisi konfirmasi Sitrep perlu dicek ke Ditjen PKH. Resolusi bulanan: "
                "tanggal pasti tidak diketahui. Tidak ada ambang numerik: satu kejadian terkonfirmasi sudah memenuhi."},
    {"kode": "H3", "sektor": "hewan", "status": ADAPTASI, "jenis": "indikasi_klb",
     "nama": "Deteksi agen HPAI terkonfirmasi lab pada unggas (mingguan)",
     "definisi": lambda t: ("Hasil lab positif (sedikitnya 1) untuk penyakit yang diatur sebagai relevan (bawaan HPAI) pada data hewan mingguan, di wilayah itu atau "
                            f"tetangganya dalam ±{t.JENDELA_HEWAN_MINGGU} minggu (14 hari = masa inkubasi tingkat kawanan menurut WOAH)."),
     "sumber": f"{WOAH}: Art. 10.4.1 butir 2(b) (definisi kejadian HPAI) dan butir 2(c) (masa inkubasi tingkat kawanan 14 hari); Art. 1.1.2 butir 5 (deteksi agen dilaporkan walau tanpa gejala).",
     "catatan": "ADAPTASI: berlaku hanya bila kolom penyakit terisi dan termasuk penyakit relevan; lab positif tanpa nama penyakit tetap sinyal statistik (H1). "
                "Jendela tetangga ±2 minggu mengikuti masa inkubasi 14 hari, tetapi aturan 'tetangga' itu sendiri bukan dari rujukan."},
    {"kode": "L1", "sektor": "lingkungan", "status": RANCANGAN, "jenis": "penyerta",
     "nama": "Anomali curah hujan atau suhu",
     "definisi": lambda t: (f"Nilai menyimpang lebih dari {t.Z_LINGKUNGAN:g} SD dari riwayat wilayah itu sendiri pada minggu yang sama "
                            f"±{t.JENDELA_MUSIM} minggu di tahun sebelumnya (minimal {t.MIN_TITIK_LINGKUNGAN} titik; cadangan: riwayat 3 tahun)."),
     "sumber": "Rancangan SINYAL; tidak ada ambang resmi anomali iklim untuk penyakit dalam dokumen yang dipakai. Sebagai pembanding: ambang 1,5 "
               "mirip batas kategori 'sangat basah/kering' pada Standardized Precipitation Index (McKee dkk., 1993; WMO-No. 1090). "
               "Pembanding ini dari pengetahuan umum dan BELUM diverifikasi terhadap dokumennya.",
     "catatan": "SINYAL memakai z biasa pada data mingguan, bukan SPI (yang memakai distribusi gamma dan akumulasi 1 bulan atau lebih). "
                "Menjadi pendorong (konteks), bukan bukti kasus. Hubungan iklim dengan penyakit tertentu belum dimodelkan."},
    {"kode": "S1", "sektor": "skor", "status": RANCANGAN, "jenis": "komposit",
     "nama": "Sektor bersinyal = jumlah sektor yang bersinyal",
     "definisi": lambda t: ("Jumlah sektor bersinyal (0 sampai 3) adalah banyaknya sektor (manusia, hewan, lingkungan) yang punya sedikitnya satu sinyal pada satu kab/kota dan minggu. "
                            "Dua sektor disebut 'perlu ditinjau' dan tiga 'prioritas'."),
     "sumber": "Rancangan SINYAL untuk triangulasi lintas sektor; bukan klasifikasi Kemenkes.",
     "catatan": "Alat bantu penapisan. Bukan penetapan KLB; keputusan tetap pada analis dan tim surveilans."},
]

# ---- rujukan resmi yang sudah dibaca tetapi BELUM dipakai menentukan sinyal (dan alasannya)
RUJUKAN_BELUM = [
    {"kode": "R2", "status": RESMI, "nama": "ILI: definisi kasus",
     "definisi": "Demam ≥ 38°C disertai batuk kurang dari 10 hari. Kolom ambang batas untuk ILI tidak terbaca pada teks PDF.",
     "sumber": f"{PEDOMAN_SKDR}, Lampiran 3 (Gambar 5), kode Y.",
     "alasan": "Perlu dicek langsung pada halaman PDF sebelum aturan naik 2× (M3) dipasang untuk ILI; sementara M3 hanya untuk SARI."},
    {"kode": "R3", "status": RESMI, "nama": "Tersangka flu burung: 1 kasus",
     "definisi": ("1 kasus tersangka sudah menjadi alert: ILI dengan kontak unggas sakit atau mati mendadak (atau produk unggas), "
                  "ATAU leukopenia, ATAU pneumonia, dalam 7 hari terakhir."),
     "sumber": f"{PEDOMAN_SKDR}, Lampiran 3 (Gambar 5), kode J.",
     "alasan": "Butuh data kasus individual dan riwayat kontak; SINYAL hanya memakai data agregat."},
    {"kode": "R5", "status": RESMI, "nama": "Kenaikan kematian kasus (CFR) ≥ 50%",
     "definisi": "Angka kematian kasus naik 50% atau lebih dibanding periode sebelumnya pada kurun waktu yang sama.",
     "sumber": f"{PERMENKES_1501}, huruf f.",
     "alasan": "Butuh data kematian kasus; belum ada pada sumber yang dipakai."},
    {"kode": "R6", "status": RESMI, "nama": "Klaster penyakit tidak lazim",
     "definisi": "Dua atau lebih kasus atau kematian bergejala sama di satu kelompok masyarakat atau desa dalam ≤ 7 hari, yang tidak masuk definisi penyakit lain.",
     "sumber": f"{PEDOMAN_SKDR}, Lampiran 3 (Gambar 5), kode T.",
     "alasan": "Butuh laporan klaster dari petugas (surveilans berbasis kejadian), bukan data agregat mingguan."},
]


def aturan_terpakai(t):
    """Aturan terpakai dengan definisi dan parameter yang sudah diisi dari triangulasi (modul t)."""
    return [{**a, "definisi": a["definisi"](t), "label_status": LABEL_STATUS[a["status"]],
             "label_jenis": JENIS_SINYAL.get(a["jenis"], ("Komposit (jumlah sektor bersinyal)", ""))[0]} for a in ATURAN]


def jenis_kode(kode):
    return next((a["jenis"] for a in ATURAN if a["kode"] == kode), None)


def rujukan_belum():
    return [{**r, "label_status": LABEL_STATUS[r["status"]]} for r in RUJUKAN_BELUM]


def kode_terpakai():
    return {a["kode"] for a in ATURAN}
