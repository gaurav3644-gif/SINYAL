"""Evaluasi surveilans menurut model logika (theory of change): Masukan -> Aktivitas -> Keluaran -> Hasil -> Dampak.

Kerangka lima tahap mengikuti model logika surveilans One Health berbasis komunitas (Parai dkk., Front Public Health 2025,
Figure 4; slide presentasi narasumber). Tiap indikator punya status keterukuran yang JUJUR:
  terukur       dihitung dari data aplikasi ini
  sebagian      ada proksi, tetapi bukan ukuran yang dimaksud
  belum terukur aplikasi belum mencatatnya (atau memang di luar jangkauan aplikasi); catatan menyebut apa yang dibutuhkan
Dampak (beban penyakit turun, sistem lebih tangguh) tidak dapat disimpulkan dari data operasional saja; tidak ada angka palsu di sana.
"""
from datetime import date, timedelta
from statistics import median

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone

from . import koordinasi as KO
from . import kesehatan as KS
from .models import (DataHewan, DataLingkungan, DataManusia, Notifikasi, ProfilKoordinasi, SelSkor, Sinyal, SumberData,
                     TarikanData, UjiPrakiraan, Unggahan, Wilayah)
from . import triangulasi as T

TERUKUR, SEBAGIAN, BELUM = "terukur", "sebagian", "belum terukur"


def _i(nama, nilai, status, catatan="", tautan=""):
    return {"nama": nama, "nilai": nilai, "status": status, "catatan": catatan, "tautan": tautan}


def _persen(a, b):
    return f"{100 * a / b:.0f}%" if b else "–"


def _sejak_minggu(hari_ini, n_minggu):
    t, m, _ = (hari_ini - timedelta(weeks=n_minggu)).isocalendar()
    return Q(tahun__gt=t) | Q(tahun=t, minggu__gte=m)


def _mode():
    modes = T.mode_tersedia()
    return modes[0] if modes else "publik"


def kinerja(sekarang=None):
    sekarang = sekarang or timezone.now()
    hari_ini = sekarang.date()
    mode = _mode()
    kes = KS.kesehatan_semua(sekarang)
    aktif = [d for d in kes if d["status"] != "tidak aktif"]
    sehat = [d for d in aktif if d["tingkat"] == "baik"]
    total_wilayah = Wilayah.objects.count()
    tiga_puluh = sekarang - timedelta(days=30)
    sembilan_puluh = sekarang - timedelta(days=90)

    # ------------------------------------------------------------ Masukan
    profil = list(ProfilKoordinasi.objects.select_related("pengguna"))
    per_domain = {}
    for p in profil:
        c = KO._cakupan(p)
        per_domain.setdefault(p.domain, set()).update(Wilayah.objects.values_list("kode", flat=True) if not c else c - {"-"})
    labels = dict(KO.LAPISAN_CHOICES)
    penanggung = "; ".join(f"{labels[d]}: {len(k)} kab/kota" for d, k in sorted(per_domain.items())) or "belum ada"
    masukan = [
        _i("Sistem sumber data aktif dan sehat", f"{len(sehat)} dari {len(aktif)}", TERUKUR,
           "Sumber yang tidak aktif (tanpa kunci atau alamat) tidak dihitung. Rinciannya di Kualitas data (tab Sumber publik).", "sumber_publik"),
        _i("Kab/kota dengan penanggung jawab sektor", penanggung, TERUKUR,
           f"Dari {total_wilayah} kab/kota di master wilayah. Penanggung jawab = akun koordinator sektor (kolaborasi antarsektor).", "akses"),
        _i("Pengguna aktif", str(get_user_model().objects.filter(is_active=True).count()),
           TERUKUR, "Rincian peran dan izin di halaman Hak akses (bila Anda berhak).", "akses"),
        _i("Dukungan pemerintah daerah, pendanaan, logistik", "–", BELUM,
           "Tidak tercatat di aplikasi. Butuh isian terstruktur (mis. kuesioner penilaian mandiri) dari daerah pilot."),
        _i("Pelatihan dan peningkatan kapasitas", "–", BELUM, "Tidak tercatat. Butuh catatan peserta dan sesi pelatihan."),
    ]

    # ------------------------------------------------------------ Aktivitas
    tarikan = list(TarikanData.objects.filter(mulai__gte=tiga_puluh).exclude(status="berjalan").values_list("status", flat=True))
    notif = Notifikasi.objects.filter(dibuat__gte=tiga_puluh)
    skor_akhir = SelSkor.objects.filter(mode=mode).order_by("-tahun", "-minggu").values_list("tahun", "minggu").first()
    aktivitas = [
        _i("Penarikan data dari sumber (30 hari)", f"{len(tarikan)} tarikan, {_persen(sum(1 for s in tarikan if s != 'gagal'), len(tarikan))} berhasil",
           TERUKUR, "Berhasil termasuk berhasil sebagian.", "sumber_publik"),
        _i("Perhitungan skor triangulasi", f"terakhir sampai minggu {skor_akhir[0]}-W{skor_akhir[1]:02d}" if skor_akhir else "belum ada", TERUKUR,
           "Sistem surveilans One Health untuk deteksi dini: sinyal dihitung ulang setelah data masuk.", "tentang"),
        _i("Notifikasi koordinasi lintas sektor (30 hari)",
           f"{notif.count()} dikirim ({notif.filter(otomatis=True).count()} otomatis, {notif.filter(otomatis=False).count()} manual)", TERUKUR,
           "", "koordinasi"),
        _i("Unggahan data dari petugas, diimpor (30 hari)", str(Unggahan.objects.filter(waktu__gte=tiga_puluh, status="diimpor").count()), TERUKUR,
           "", "unggah"),
        _i("Rapat koordinasi multisektor, konsultasi pemangku kepentingan, kampanye kesadaran", "–", BELUM,
           "Tidak tercatat. Keputusan rapat dicatat di Tinjauan temuan, tetapi belum diukur sebagai indikator."),
    ]

    # ------------------------------------------------------------ Keluaran
    sejak12 = _sejak_minggu(hari_ini, 12)
    def n_wil(model, **f):
        qs = model.objects.filter(sejak12)
        if mode != "gabungan":
            qs = qs.filter(is_sintetis=(mode == "sintetis"))
        return qs.filter(**f).values("wilayah_id").distinct().count()
    sinyal12 = SelSkor.objects.filter(sejak12, mode=mode)
    izin = list(SumberData.objects.values_list("status_izin", flat=True))
    jelas = sum(1 for s in izin if s in ("lisensi_terbuka", "izin_tertulis"))
    keluaran = [
        _i("Platform surveilans One Health beroperasi", "ya" if skor_akhir else "belum ada data", TERUKUR,
           "Peta sinyal, Tinjauan temuan, Koordinasi, Kualitas data, dan Metode tersedia.", "peta"),
        _i("Cakupan data 12 minggu terakhir (kab/kota)",
           f"manusia {n_wil(DataManusia)}, hewan {n_wil(DataHewan)}, lingkungan {n_wil(DataLingkungan)} dari {total_wilayah}", TERUKUR,
           "Data manusia hanya dari lokasi sentinel; hewan dari laporan PKH dan unggahan.", "kelengkapan"),
        _i("Sinyal dihasilkan (12 minggu)", f"{sinyal12.filter(skor__gte=2).count()} temuan lintas sektor, {sinyal12.filter(skor=3).count()} dengan tiga sektor bersinyal",
           TERUKUR, "", "sinyal"),
        _i("Prakiraan eksperimental yang lolos uji", str(UjiPrakiraan.objects.filter(lolos=True).count()), TERUKUR,
           "Tidak memengaruhi sektor bersinyal; lihat halaman Prakiraan.", "prakiraan"),
        _i("Izin atau perjanjian penggunaan data antarsektor jelas", f"{jelas} dari {len(izin)} sumber", TERUKUR,
           "Jelas = lisensi terbuka atau izin tertulis. Sentinel masih menunggu izin tertulis; DHIS2 menunggu perjanjian.", "sumber_publik"),
        _i("Tenaga terlatih dan sesi sosialisasi", "–", BELUM, "Tidak tercatat."),
    ]

    # ------------------------------------------------------------ Hasil
    lags = [d["lag_minggu"] for d in aktif if d["lag_minggu"] is not None]
    sentinel = DataManusia.objects.filter(sejak12, sumber_id__in=("sentinel_pkm", "sentinel_rs"), is_sintetis=False)
    lokasi = sentinel.values("wilayah_id").distinct().count()
    terlapor = sentinel.values("wilayah_id", "tahun", "minggu").distinct().count()
    nt = list(Notifikasi.objects.filter(dibuat__gte=sembilan_puluh))
    ditanggapi = [n for n in nt if n.status in ("ditanggapi", "selesai")]
    jam = [(n.waktu_tanggapan - n.dibuat).total_seconds() / 3600 for n in ditanggapi if n.waktu_tanggapan]
    lewat = [n for n in nt if n.lewat_tenggat]
    # tepat waktu: hanya notifikasi yang tenggatnya sudah berlalu atau sudah ditanggapi (yang masih berjalan belum bisa dinilai)
    from django.utils import timezone as _tz
    dinilai = [n for n in nt if n.tenggat and (n.waktu_tanggapan or n.tenggat < _tz.now())]
    tepat = [n for n in dinilai if n.waktu_tanggapan and n.waktu_tanggapan <= n.tenggat]
    sinyal2 = Sinyal.objects.filter(sejak12, mode=mode)
    hasil = [
        _i("Keterlambatan data (median, minggu)", f"{median(lags):.0f}" if lags else "–", TERUKUR if lags else BELUM,
           "Selisih minggu amatan terbaru dengan hari ini di seluruh sumber. Dasar 'data real-time untuk keputusan'.", "sumber_publik"),
        _i("Kelengkapan pelaporan sentinel (12 minggu)", _persen(terlapor, lokasi * 12) if lokasi else "–", TERUKUR if lokasi else BELUM,
           "Persen (lokasi × minggu) yang melapor. Minggu tanpa laporan bukan nol.", "kelengkapan"),
        _i("Notifikasi ditanggapi (90 hari)", f"{_persen(len(ditanggapi), len(nt))} ({len(ditanggapi)} dari {len(nt)})", TERUKUR if nt else BELUM,
           "Deteksi dini yang ditindaklanjuti lintas sektor.", "koordinasi"),
        _i("Waktu tanggapan (median, jam)", f"{median(jam):.0f}" if jam else "–", TERUKUR if jam else BELUM, "Dari notifikasi dibuat sampai ditanggapi."),
        _i("Ditanggapi sebelum tenggat (90 hari)", f"{_persen(len(tepat), len(dinilai))} ({len(tepat)} dari {len(dinilai)})" if dinilai else "–",
           TERUKUR if dinilai else BELUM, "Hanya notifikasi yang tenggatnya sudah berlalu atau sudah ditanggapi; yang masih berjalan belum dinilai.", "koordinasi"),
        _i("Notifikasi lewat tenggat belum ditanggapi", str(len(lewat)), TERUKUR if nt else BELUM, "", "koordinasi"),
        _i("Temuan lintas sektor yang sudah ditinjau (12 minggu)",
           _persen(sinyal2.exclude(status="baru").count(), sinyal2.count()), SEBAGIAN if sinyal2.exists() else BELUM,
           "Proksi: 'ditinjau' belum berarti terverifikasi.", "tinjauan"),
        _i("Respons alert: temuan yang sudah diverifikasi (12 minggu)",
           _persen(sinyal2.exclude(hasil_verifikasi="belum").count(), sinyal2.count()), TERUKUR if sinyal2.exists() else BELUM,
           "Pedoman SKDR menargetkan respons alert minimal 80% dalam 24 jam. Persentase ini dihitung sejak verifikasi dicatat; ketepatan 24 jam belum dapat "
           "dinilai karena waktu munculnya sinyal belum dicatat.", "tinjauan"),
        _i("Hasil verifikasi: benar dan tidak benar (12 minggu)",
           f"{sinyal2.filter(hasil_verifikasi='benar').count()} benar, {sinyal2.filter(hasil_verifikasi='tidak_benar').count()} tidak benar",
           TERUKUR if sinyal2.exclude(hasil_verifikasi="belum").exists() else BELUM,
           "Dasar menilai ketepatan sinyal (berapa alarm palsu) sebelum aturan dianggap valid.", "tinjauan"),
        _i("Kesadaran komunitas dan praktik aman", "–", BELUM, "Di luar jangkauan data aplikasi ini."),
    ]

    # ------------------------------------------------------------ Dampak
    dampak = [
        _i("Beban penyakit lebih rendah", "belum dapat disimpulkan", BELUM,
           "Butuh hasil verifikasi tiap sinyal (terkonfirmasi atau alarm palsu), data kejadian nyata, dan pembandingan sebelum dan sesudah. "
           "Data operasional saja tidak boleh dibaca sebagai dampak."),
        _i("Sistem kesehatan lebih tangguh dan tanggap", "belum dapat disimpulkan", BELUM,
           "Kelak dari tren waktu tanggapan dan ketepatan sinyal (butuh pencatatan hasil verifikasi dan beberapa bulan data)."),
        _i("Model dapat direplikasi dan diskalakan", f"{sum(1 for k in per_domain.values() if k)} sektor punya penanggung jawab; "
           f"{len(sehat)} sumber sehat", SEBAGIAN,
           "Proksi kesiapan: kontrak data baku, konektor DHIS2, daftar aturan bersumber, dan akses hierarkis. Replikasi nyata baru terbukti di daerah kedua.", "tentang"),
    ]
    tahap = [
        {"kode": "masukan", "judul": "Masukan", "ket": "Kolaborasi antarsektor, sistem surveilans, infrastruktur, kapasitas, dukungan daerah.", "indikator": masukan},
        {"kode": "aktivitas", "judul": "Aktivitas", "ket": "Konsultasi pemangku kepentingan, sistem surveilans berjalan, rapat koordinasi, kampanye kesadaran.", "indikator": aktivitas},
        {"kode": "keluaran", "judul": "Keluaran", "ket": "Platform operasional, data prevalensi dan penularan, tenaga terlatih, perjanjian antarsektor.", "indikator": keluaran},
        {"kode": "hasil", "judul": "Hasil", "ket": "Deteksi dan pelaporan dini, data real-time untuk keputusan, kesadaran komunitas.", "indikator": hasil},
        {"kode": "dampak", "judul": "Dampak", "ket": "Beban penyakit lebih rendah, sistem tangguh, model yang dapat direplikasi.", "indikator": dampak},
    ]
    for t in tahap:
        s = [i["status"] for i in t["indikator"]]
        t["n_terukur"], t["n_total"] = s.count(TERUKUR), len(s)
    return {"tahap": tahap, "saran": SARAN, "pertanyaan": PERTANYAAN_KEPUTUSAN, "mode": mode, "dibuat": sekarang}


# Pertanyaan keputusan (Bluesquare: "data hanya bernilai bila menjawab pertanyaan konkret") -> halaman yang menjawabnya
PERTANYAAN_KEPUTUSAN = [
    ("Dinas kesehatan", "Kab/kota mana yang perlu ditinjau minggu ini, dan apa penyebab sinyalnya?", "peta", "Peta sinyal: Perlu perhatian"),
    ("Dinas peternakan", "Apakah ada kematian mendadak atau lab zoonosis positif di wilayah saya atau tetangga?", "sinyal", "Tinjauan temuan (sektor hewan)"),
    ("Dinas lingkungan / BMKG", "Apakah ada anomali hujan, suhu, atau asap yang mendahului lonjakan kasus?", "peta", "Peta sinyal dan detail wilayah"),
    ("Koordinator lintas sektor", "Sinyal mana yang belum ditanggapi sektor lain dan sudah lewat tenggat?", "koordinasi", "Koordinasi"),
    ("Pimpinan / peneliti", "Seberapa lengkap dan tepat waktu data yang mendasari sinyal ini?", "kelengkapan", "Kualitas data (kelengkapan pelapor dan kesehatan sumber)"),
]

# Saran dan rekomendasi dari narasumber (HISP, Bluesquare, FAO, Frontiers) dan status penerapannya di SINYAL
SARAN = [
    ("Repositori data One Health nasional: integrasi DHIS2, sistem veteriner, dan sumber iklim (ERA5)", "sebagian",
     "Konektor DHIS2 baca saja, kontrak data baku, Open-Meteo ERA5, Sitrep PKH. Belum: iSIKHNAS langsung dan data satwa liar KLHK."),
    ("Dasbor interaktif real-time dan lapisan GIS dengan indikator iklim dan data lab", "sudah", "Peta sinyal, grafik wilayah dengan hujan, suhu, titik panas, PM2.5, dan lab zoonosis."),
    ("Alat stratifikasi risiko multisektor", "sudah", "Jumlah sektor bersinyal (0-3) dengan alasan dan kode aturan bersumber."),
    ("Alur digital dari notifikasi sampai respons", "sudah", "Notifikasi lintas sektor, tenggat, eskalasi manual, status selesai."),
    ("Surveilans berbasis kejadian (event-based) dan pelaporan lapangan lewat ponsel", "rencana",
     "Formulir laporan kejadian (kejadian atau rumor) yang ramah ponsel; tidak memengaruhi sektor bersinyal. Menutup celah flu burung 1 kasus dan klaster tidak lazim."),
    ("Integrasi variabel iklim dengan data epidemiologi", "sudah", "Hujan, suhu, titik panas, PM2.5; hujan dan suhu menjadi sinyal penyerta, sisanya konteks."),
    ("Variabel penggunaan lahan sebagai pendorong, di samping hujan dan suhu (Bluesquare)", "belum",
     "Belum ada tutupan lahan atau indeks vegetasi (mis. NDVI/EVI) sebagai konteks. Relevan untuk deforestasi dan perubahan habitat (slide 4, 52)."),
    ("Akuntabilitas alur digital: siapa melakukan apa dan kapan (Bluesquare)", "sudah", "Log audit yang tidak dapat diubah, riwayat status, dan pencatatan penanggap notifikasi."),
    ("Model prediktif dan identifikasi hotspot; AI hanya bila metode klasik tidak cukup", "sebagian",
     "Prakiraan sederhana dengan backtest dan syarat tampil, berlabel eksperimental. Hotspot dan model lanjutan belum."),
    ("Kerangka penilaian risiko selaras WHO", "belum", "Belum dipetakan ke kerangka penilaian risiko WHO (mis. TIPRA)."),
    ("Skenario dan dasbor peringatan dini untuk perencanaan", "belum", "Belum ada pembanding skenario."),
    ("Mengatasi tantangan: data terfragmentasi", "sudah", "Kontrak data baku dan konektor banyak sumber."),
    ("Mengatasi tantangan: peringatan terlambat", "sebagian", "Penjadwalan mingguan dan kesehatan konektor; notifikasi otomatis. Keterlambatan sumber resmi di luar kendali."),
    ("Mengatasi tantangan: koordinasi antarsektor lemah", "sebagian", "Ruang koordinasi dengan penanggung jawab per sektor dan daerah; ruang diskusi dan keputusan rapat ada di Tinjauan temuan."),
    ("Mengatasi tantangan: tata kelola dan keamanan data", "sebagian",
     "Log audit, izin halus, akses hierarkis, status izin data per sumber. Belum: perjanjian berbagi data tertulis per sumber."),
    ("Menyiapkan kebutuhan keputusan sebelum model (Bluesquare)", "sebagian", "Pertanyaan keputusan per pemangku kepentingan di bawah; belum diuji dengan pengguna."),
    ("Pipeline otomatis yang dipelihara, versi dan dapat ditinjau (Bluesquare)", "sebagian",
     "Pemetaan dan aturan berbentuk berkas bersumber, uji otomatis, jadwal dan kesehatan konektor. Belum: runbook pemeliharaan."),
    ("Narasi otomatis yang mudah dibaca pengambil keputusan (Bluesquare)", "rencana",
     "Ringkasan naratif berbasis aturan (bukan model bahasa) per kab/kota dan minggu, untuk Tinjauan temuan."),
    ("Umpan balik dari inti ke sistem sumber (HISP)", "sebagian", "Kualitas data (kelengkapan pelapor dan kesehatan sumber); belum ada umpan balik terstruktur ke pengelola sumber."),
    ("Hak akses terperinci: peran, unit organisasi hierarkis, kelompok pengguna, berbagi per objek (HISP)", "sebagian",
     "Peran sebagai paket izin, izin halus, cakupan provinsi mewarisi kab/kota. Belum: kelompok pengguna dan berbagi per objek."),
]
