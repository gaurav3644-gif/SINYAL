"""Model data SINYAL.

Unit analisis = SEL TRIANGULASI: wilayah (kode Kemendagri kab/kota) x minggu ISO.
Semua tabel hanya berisi data AGREGAT (tanpa data individu/pasien).
"""
from datetime import date

from django.conf import settings
from django.db import models

LAPISAN_MANUSIA, LAPISAN_HEWAN, LAPISAN_LINGKUNGAN = "manusia", "hewan", "lingkungan"
LAPISAN_CHOICES = [
    (LAPISAN_MANUSIA, "Manusia"),
    (LAPISAN_HEWAN, "Hewan"),
    (LAPISAN_LINGKUNGAN, "Lingkungan"),
]


class IdentitasGoogle(models.Model):
    """Google OpenID Connect subject. Never link accounts by email alone."""
    sub = models.CharField(max_length=255, unique=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)


class Wilayah(models.Model):
    kode = models.CharField("Kode Kemendagri", max_length=4, primary_key=True)
    nama = models.CharField(max_length=100)
    jenis = models.CharField(max_length=20)  # Kabupaten / Kota
    provinsi = models.CharField(max_length=60)
    geojson = models.JSONField("Geometri (GeoJSON, disederhanakan)")
    titik_lon = models.FloatField("Titik representatif (bujur)", null=True, blank=True)
    titik_lat = models.FloatField("Titik representatif (lintang)", null=True, blank=True)
    tetangga = models.ManyToManyField("self", blank=True, symmetrical=True)

    class Meta:
        ordering = ["kode"]
        verbose_name_plural = "wilayah"

    def __str__(self):
        return f"{self.kode} {self.nama}"


class SumberData(models.Model):
    """Satu sistem sumber (SKDR, iSIKHNAS, CHIRPS, ...)."""

    kode = models.CharField(max_length=30, primary_key=True)
    nama = models.CharField(max_length=120)
    lapisan = models.CharField(max_length=12, choices=LAPISAN_CHOICES)
    pemilik = models.CharField("Instansi pemilik", max_length=120, blank=True)
    IZIN = [("belum_jelas", "Belum jelas"), ("lisensi_terbuka", "Lisensi terbuka"), ("izin_tertulis", "Izin tertulis"),
            ("perjanjian_diperlukan", "Perjanjian diperlukan")]
    status_izin = models.CharField("Status izin penggunaan data", max_length=24, choices=IZIN, default="belum_jelas")
    catatan_izin = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["lapisan", "kode"]
        verbose_name_plural = "sumber data"

    def __str__(self):
        return self.nama


class BarisDataBase(models.Model):
    wilayah = models.ForeignKey(Wilayah, on_delete=models.PROTECT)
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField("Minggu ISO")
    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    unggahan = models.ForeignKey("Unggahan", null=True, blank=True, on_delete=models.SET_NULL)
    is_sintetis = models.BooleanField("Data contoh/sintetis", default=False)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

    @property
    def tanggal_minggu(self):
        return date.fromisocalendar(self.tahun, self.minggu, 1)


class DataManusia(BarisDataBase):
    jumlah_ili = models.PositiveIntegerField("Jumlah kasus ILI", null=True, blank=True)
    jumlah_sari = models.PositiveIntegerField("Jumlah kasus SARI", null=True, blank=True)
    spesimen_diperiksa = models.PositiveIntegerField(null=True, blank=True)
    influenza_positif = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        unique_together = [("wilayah", "tahun", "minggu", "sumber", "is_sintetis")]
        indexes = [models.Index(fields=["tahun", "minggu"])]
        verbose_name_plural = "data manusia"


SPESIES_CHOICES = [
    ("unggas", "Unggas"),
    ("babi", "Babi"),
    ("satwa_liar", "Satwa liar"),
    ("lainnya", "Lainnya"),
]


class DataHewan(BarisDataBase):
    spesies = models.CharField(max_length=20, choices=SPESIES_CHOICES)
    penyakit = models.CharField("Penyakit (kode, kosong = tidak disebut)", max_length=20, blank=True, default="")
    jumlah_sakit = models.PositiveIntegerField(default=0)
    jumlah_mati_mendadak = models.PositiveIntegerField(default=0)
    sampel_diperiksa = models.PositiveIntegerField(null=True, blank=True)
    lab_positif = models.PositiveIntegerField("Lab zoonosis positif", null=True, blank=True)

    class Meta:
        unique_together = [("wilayah", "tahun", "minggu", "sumber", "spesies", "penyakit", "is_sintetis")]
        indexes = [models.Index(fields=["tahun", "minggu"])]
        verbose_name_plural = "data hewan"


class DataLingkungan(BarisDataBase):
    curah_hujan_mm = models.FloatField("Curah hujan mingguan (mm)", null=True, blank=True)
    suhu_rata_c = models.FloatField("Suhu rata-rata (°C)", null=True, blank=True)
    kelembapan_rh = models.FloatField("Kelembapan relatif rata-rata (%)", null=True, blank=True)
    hari_data = models.PositiveSmallIntegerField("Jumlah hari berdata dalam minggu", null=True, blank=True)

    class Meta:
        unique_together = [("wilayah", "tahun", "minggu", "sumber", "is_sintetis")]
        indexes = [models.Index(fields=["tahun", "minggu"])]
        verbose_name_plural = "data lingkungan"


class Unggahan(models.Model):
    STATUS = [("divalidasi", "Divalidasi (belum diimpor)"), ("diimpor", "Diimpor"), ("dibatalkan", "Dibatalkan"),
              ("ditarik", "Ditarik kembali")]
    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    nama_file = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64)
    pengunggah = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    waktu = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, choices=STATUS, default="divalidasi")
    jumlah_lolos = models.PositiveIntegerField(default=0)
    jumlah_peringatan = models.PositiveIntegerField(default=0)
    jumlah_ditolak = models.PositiveIntegerField(default=0)
    laporan = models.JSONField(default=list)  # hasil validasi per baris
    is_sintetis = models.BooleanField(default=False)
    berkas_asli = models.ForeignKey("BerkasAsli", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="unggahan")
    # Nilai lama baris yang ditimpa saat impor ({"ubah": [{"id", "lama": {...}}]}); None = diimpor sebelum fitur tarik kembali
    jejak_impor = models.JSONField(null=True, blank=True)
    waktu_tarik = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-waktu"]
        verbose_name_plural = "unggahan"


MODE_DATA = [("publik", "Publik asli"), ("sintetis", "Sintetis"), ("gabungan", "Gabungan")]


class SelSkor(models.Model):
    """Hasil perhitungan per sel triangulasi (dihitung ulang, jangan diedit manual).

    Dihitung terpisah per MODE data: publik (is_sintetis=False), sintetis, gabungan.
    """

    mode = models.CharField(max_length=10, choices=MODE_DATA, default="sintetis")
    wilayah = models.ForeignKey(Wilayah, on_delete=models.CASCADE)
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField()
    manusia_aktif = models.BooleanField(default=False)
    hewan_aktif = models.BooleanField(default=False)
    lingkungan_aktif = models.BooleanField(default=False)
    ada_data_manusia = models.BooleanField(default=False)
    ada_data_hewan = models.BooleanField(default=False)
    ada_data_lingkungan = models.BooleanField(default=False)
    skor = models.PositiveSmallIntegerField(default=0)
    alasan = models.JSONField(default=dict)
    konteks_aktif = models.BooleanField("Indikator konteks nasional aktif (tidak dihitung dalam skor kecuali dikonfigurasi)",
                                        default=False)
    dihitung = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("mode", "wilayah", "tahun", "minggu")]
        indexes = [models.Index(fields=["mode", "tahun", "minggu"]), models.Index(fields=["skor"])]

    @property
    def kategori(self):
        return {3: "Prioritas", 2: "Perlu ditinjau"}.get(self.skor, "—")

    @property
    def tanggal_minggu(self):
        return date.fromisocalendar(self.tahun, self.minggu, 1)


class Sinyal(models.Model):
    """Status tindak lanjut analis untuk sel dengan skor >= 2.

    Disimpan terpisah dari SelSkor agar status & catatan tidak hilang saat skor dihitung ulang.
    """

    STATUS = [
        ("baru", "Baru"),
        ("ditinjau", "Ditinjau"),
        ("diteruskan", "Diteruskan"),
        ("diabaikan", "Diabaikan"),
    ]
    mode = models.CharField(max_length=10, choices=MODE_DATA, default="sintetis")
    wilayah = models.ForeignKey(Wilayah, on_delete=models.CASCADE)
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=12, choices=STATUS, default="baru")
    catatan = models.TextField(blank=True)
    # Verifikasi dan respons menurut Pedoman SKDR: hasil verifikasi, upaya yang dilakukan, rencana tindak lanjut
    VERIFIKASI = [("belum", "Belum diverifikasi"), ("benar", "Benar (kejadian atau kasus ditemukan)"),
                  ("tidak_benar", "Tidak benar (data salah atau alarm palsu)")]
    hasil_verifikasi = models.CharField(max_length=12, choices=VERIFIKASI, default="belum")
    upaya = models.TextField("Upaya yang telah dilakukan (penyelidikan epidemiologi dan hasilnya)", max_length=2000, blank=True)
    rencana_tindak_lanjut = models.TextField(max_length=2000, blank=True)
    waktu_verifikasi = models.DateTimeField(null=True, blank=True)
    diperbarui_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("mode", "wilayah", "tahun", "minggu")]
        ordering = ["-tahun", "-minggu"]
        verbose_name_plural = "sinyal"


class AuditLog(models.Model):
    waktu = models.DateTimeField(auto_now_add=True, db_index=True)
    pengguna = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    aksi = models.CharField(max_length=40)
    objek = models.CharField(max_length=200, blank=True)
    detail = models.JSONField(default=dict, blank=True)
    alamat_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-waktu"]

    def save(self, *args, **kwargs):
        if self.pk:  # log hanya boleh ditambah, tidak diubah
            raise ValueError("AuditLog bersifat append-only")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("AuditLog bersifat append-only")


class PemetaanFormat(models.Model):
    """Pemetaan kolom tersimpan per 'sidik jari' format (hash nama kolom ternormalisasi + sumber)."""

    sidik = models.CharField("Sidik jari format", max_length=64, unique=True)
    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    kolom = models.JSONField(default=list)        # nama kolom asli (contoh)
    pemetaan = models.JSONField(default=dict)     # {kunci_kolom: field}
    opsi = models.JSONField(default=dict)         # format, ukuran_lebar, n_header
    dibuat_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    dibuat = models.DateTimeField(auto_now_add=True)
    diperbarui = models.DateTimeField(auto_now=True)
    jumlah_pakai = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name_plural = "pemetaan format"


class AliasWilayah(models.Model):
    """Nama wilayah tak baku -> kode Kemendagri (hasil pemetaan manual analis)."""

    alias = models.CharField(max_length=150, unique=True)  # ternormalisasi
    nama_asli = models.CharField(max_length=150)
    kode = models.CharField(max_length=4)
    dibuat_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "alias wilayah"

    def __str__(self):
        return f"{self.nama_asli} -> {self.kode}"


class BerkasAsli(models.Model):
    """File asli unggahan format bebas (disimpan di MEDIA_ROOT privat, tidak disajikan publik)."""

    STATUS = [("pratinjau", "Pratinjau pemetaan"), ("dikonfirmasi", "Dikonfirmasi")]
    berkas = models.FileField(upload_to="berkas_asli/%Y/%m/")
    nama_file = models.CharField(max_length=255)
    sha256 = models.CharField(max_length=64, db_index=True)
    ukuran = models.PositiveIntegerField(default=0)
    pengunggah = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    waktu = models.DateTimeField(auto_now_add=True)
    sumber_pilihan = models.CharField(max_length=30, default="otomatis")
    tahun_default = models.PositiveSmallIntegerField(null=True, blank=True)
    opsi = models.JSONField(default=dict, blank=True)   # sheet, baris_header, format, pemetaan, wilayah_manual, ...
    sidik = models.CharField(max_length=64, blank=True)
    pemetaan_format = models.ForeignKey(PemetaanFormat, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=14, choices=STATUS, default="pratinjau")
    is_sintetis = models.BooleanField(default=False)

    class Meta:
        ordering = ["-waktu"]
        verbose_name_plural = "berkas asli"


# ---------------------------------------------------------------------------- Data publik (konektor)
TINGKAT = [("nasional", "Nasional"), ("provinsi", "Provinsi"), ("kabupaten", "Kabupaten/kota")]


class TarikanData(models.Model):
    """Satu kali menjalankan konektor data publik (log status untuk halaman 'Sumber publik')."""

    STATUS = [("berjalan", "Berjalan"), ("berhasil", "Berhasil"), ("sebagian", "Berhasil sebagian"),
              ("gagal", "Gagal")]
    konektor = models.CharField(max_length=30, db_index=True)
    mulai = models.DateTimeField(auto_now_add=True)
    selesai = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS, default="berjalan")
    pemicu = models.CharField(max_length=60, default="perintah")    # perintah / jadwal / pengguna:<nama>
    sejak = models.CharField(max_length=10, blank=True)
    baris = models.PositiveIntegerField("Baris disimpan", default=0)
    unduhan = models.PositiveIntegerField("Berkas diunduh", default=0)
    dari_cache = models.PositiveIntegerField("Berkas dari cache", default=0)
    data_awal = models.CharField(max_length=20, blank=True)       # periode data tertua yang dimuat
    data_akhir = models.CharField(max_length=20, blank=True)      # periode data terbaru yang dimuat
    galat = models.JSONField(default=list, blank=True)            # daftar pesan galat/peringatan
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-mulai"]
        verbose_name_plural = "tarikan data publik"


class ArsipSumber(models.Model):
    """Salinan asli berkas yang diunduh konektor (disimpan privat, beralamat SHA-256)."""

    konektor = models.CharField(max_length=30, db_index=True)
    url = models.CharField(max_length=500, db_index=True)
    sha256 = models.CharField(max_length=64, db_index=True)
    path = models.CharField(max_length=300)
    ukuran = models.PositiveIntegerField(default=0)
    tipe = models.CharField(max_length=100, blank=True)
    diambil = models.DateTimeField(auto_now_add=True)
    tarikan = models.ForeignKey(TarikanData, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-diambil"]
        verbose_name_plural = "arsip sumber"


class SeriKonteks(models.Model):
    """Deret waktu tingkat NASIONAL/PROVINSI. Tidak pernah dipecah ke sel kab/kota."""

    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    tingkat = models.CharField(max_length=10, choices=TINGKAT)
    kode = models.CharField("Kode wilayah (IDN / kode provinsi 2 digit)", max_length=4)
    nama = models.CharField(max_length=80)
    indikator = models.CharField(max_length=40)
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField()
    nilai = models.FloatField(null=True, blank=True)
    catatan = models.CharField(max_length=200, blank=True)
    is_sintetis = models.BooleanField(default=False)
    tarikan = models.ForeignKey(TarikanData, null=True, blank=True, on_delete=models.SET_NULL)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("sumber", "tingkat", "kode", "indikator", "tahun", "minggu", "is_sintetis")]
        indexes = [models.Index(fields=["indikator", "kode", "tahun", "minggu"])]
        verbose_name_plural = "seri konteks (nasional/provinsi)"


class KejadianHewanBulanan(models.Model):
    """Kejadian penyakit hewan per kab/kota per BULAN (Sitrep Ditjen PKH dari iSIKHNAS).

    Resolusi asli bulanan: dalam triangulasi dianggap 'jendela kejadian' yang mencakup semua minggu ISO
    yang beririsan dengan bulan tsb. Jumlah TIDAK dibagi ke minggu.
    """

    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    wilayah = models.ForeignKey(Wilayah, on_delete=models.PROTECT)
    tahun = models.PositiveSmallIntegerField()
    bulan = models.PositiveSmallIntegerField()
    penyakit = models.CharField(max_length=20)
    kejadian = models.PositiveIntegerField(null=True, blank=True)
    kasus = models.PositiveIntegerField(null=True, blank=True)
    desa = models.PositiveIntegerField(null=True, blank=True)
    bersama = models.BooleanField("Baris asli memuat >1 kab/kota (jumlah tidak dapat dibagi)", default=False)
    teks_asli = models.CharField("Provinsi | kab/kota seperti tertulis di sumber", max_length=300)
    catatan = models.CharField(max_length=300, blank=True)
    is_sintetis = models.BooleanField(default=False)
    tarikan = models.ForeignKey(TarikanData, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-tahun", "-bulan"]
        indexes = [models.Index(fields=["penyakit", "tahun", "bulan"])]
        verbose_name_plural = "kejadian hewan bulanan"

    @property
    def periode(self):
        return f"{self.tahun}-{self.bulan:02d}"


class PeriodeLaporan(models.Model):
    """Periode yang sudah ditarik untuk sumber berperiode (mis. sitrep bulanan per penyakit).

    Tabel kosong di sumber = TIDAK ADA kasus terkonfirmasi pada periode itu (bukan 'tidak melapor').
    """

    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    penyakit = models.CharField(max_length=20, blank=True)
    tahun = models.PositiveSmallIntegerField()
    bulan = models.PositiveSmallIntegerField(null=True, blank=True)
    minggu = models.PositiveSmallIntegerField(null=True, blank=True)
    jumlah_baris = models.PositiveIntegerField(default=0)
    tidak_cocok = models.JSONField(default=list, blank=True)
    ringkasan = models.JSONField(default=dict, blank=True)   # mis. tabel spesies nasional bulan itu
    url = models.CharField(max_length=500, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    tarikan = models.ForeignKey(TarikanData, null=True, blank=True, on_delete=models.SET_NULL)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("sumber", "penyakit", "tahun", "bulan", "minggu")]
        verbose_name_plural = "periode laporan"


class StasiunUdara(models.Model):
    """Stasiun pemantau kualitas udara (mis. OpenAQ). Dipakai sebagai PEMBANDING VALIDASI; TIDAK ikut skor."""

    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    id_sumber = models.CharField("ID lokasi di sumber", max_length=30)
    nama = models.CharField(max_length=150)
    penyedia = models.CharField(max_length=100, blank=True)
    lat = models.FloatField()
    lon = models.FloatField()
    wilayah = models.ForeignKey(Wilayah, null=True, blank=True, on_delete=models.SET_NULL,
                                help_text="Kab/kota yang memuat titik stasiun (dihitung dari poligon).")
    aktif = models.BooleanField(default=True)
    data_terakhir = models.DateField(null=True, blank=True)

    class Meta:
        unique_together = [("sumber", "id_sumber")]
        verbose_name_plural = "stasiun udara"

    def __str__(self):
        return f"{self.nama} ({self.sumber_id}:{self.id_sumber})"


class UdaraMingguan(models.Model):
    """Rata-rata mingguan (minggu ISO, hari lokal WIB) satu parameter di satu stasiun. Hanya minggu dengan >= 5 hari lengkap."""

    stasiun = models.ForeignKey(StasiunUdara, on_delete=models.CASCADE)
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField()
    parameter = models.CharField(max_length=10, default="pm25")
    rerata = models.FloatField("Rata-rata mingguan (ug/m3)")
    maks = models.FloatField("Maksimum per jam dalam minggu (ug/m3)")
    n_hari = models.PositiveSmallIntegerField("Hari lengkap (>= 18 jam)")
    n_jam = models.PositiveIntegerField("Jam berdata")
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("stasiun", "tahun", "minggu", "parameter")]
        indexes = [models.Index(fields=["tahun", "minggu"])]
        verbose_name_plural = "udara mingguan"


# ---------------------------------------------------------------------------- Penduduk (penyebut)
class PendudukWilayah(models.Model):
    """Perkiraan jumlah penduduk per kab/kota per tahun (grid WorldPop dijumlahkan dalam poligon).

    Dipakai hanya sebagai PENYEBUT (laju per 100 ribu penduduk). Bukan angka resmi BPS dan tidak ikut skor.
    """

    wilayah = models.ForeignKey(Wilayah, on_delete=models.CASCADE, related_name="penduduk")
    tahun = models.PositiveSmallIntegerField()
    jumlah = models.PositiveIntegerField()
    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("wilayah", "tahun", "sumber")]
        ordering = ["wilayah_id", "-tahun"]
        verbose_name_plural = "penduduk per kab/kota"


# ---------------------------------------------------------------------------- Titik panas (NASA FIRMS)
class TitikPanasMingguan(models.Model):
    """Jumlah titik panas (deteksi kebakaran satelit) per kab/kota per minggu ISO, dari NASA FIRMS.

    KONTEKS lingkungan saja (asap, kualitas udara): tidak ikut skor. Baris hanya ada untuk kab/kota yang punya titik
    panas pada minggu itu; minggu yang sudah ditarik dicatat di PeriodeLaporan (tidak ada baris = nol titik).
    """

    wilayah = models.ForeignKey(Wilayah, on_delete=models.CASCADE, related_name="titik_panas")
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField()
    jumlah = models.PositiveIntegerField()
    frp_total = models.FloatField("Total daya radiasi api (MW)", default=0)
    sumber = models.ForeignKey(SumberData, on_delete=models.PROTECT)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("wilayah", "tahun", "minggu", "sumber")]
        indexes = [models.Index(fields=["tahun", "minggu"])]
        verbose_name_plural = "titik panas mingguan"


# ---------------------------------------------------------------------------- Koordinasi lintas sektor
class ProfilKoordinasi(models.Model):
    """Domain (sektor) tempat pengguna bertugas + cakupan kab/kota-nya.

    Cakupan wilayah kosong = semua kab/kota. Analis & superuser tidak memerlukan profil.
    """

    pengguna = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                    related_name="profil_koordinasi")
    domain = models.CharField(max_length=12, choices=LAPISAN_CHOICES)
    wilayah = models.ManyToManyField(Wilayah, blank=True, help_text="Kosong = semua kab/kota (bila provinsi juga kosong).")
    provinsi_kode = models.CharField("Provinsi (kode 2 digit, pisahkan dengan koma)", max_length=60, blank=True,
                                     help_text="Mencakup SEMUA kab/kota di provinsi itu (hierarki unit organisasi), mis. 32 atau 14,64.")

    class Meta:
        verbose_name_plural = "profil koordinasi"

    def __str__(self):
        return f"{self.pengguna} ({self.domain})"


class Notifikasi(models.Model):
    """Notifikasi dari satu domain ke domain lain di satu kab/kota: dari sebuah sinyal (otomatis atau manual) atau pesan manual bebas tanpa sinyal."""

    STATUS = [("baru", "Baru"), ("dibaca", "Dibaca"), ("ditanggapi", "Ditanggapi"), ("selesai", "Selesai")]
    sinyal = models.ForeignKey(Sinyal, null=True, blank=True, on_delete=models.CASCADE, related_name="notifikasi")  # kosong = pesan manual bebas
    wilayah = models.ForeignKey(Wilayah, on_delete=models.CASCADE)  # salinan sinyal.wilayah (kab/kota)
    dari_domain = models.CharField(max_length=12, choices=LAPISAN_CHOICES, blank=True)  # kosong = dibuat sistem
    ke_domain = models.CharField(max_length=12, choices=LAPISAN_CHOICES)
    otomatis = models.BooleanField("Dibuat otomatis oleh sistem saat skor dihitung", default=False)
    pesan = models.TextField(max_length=1000)
    dibuat_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL,
                                    related_name="notifikasi_dikirim")
    dibuat = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, choices=STATUS, default="baru")
    tanggapan = models.TextField(max_length=1000, blank=True)
    ditanggapi_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                        related_name="notifikasi_ditanggapi")
    waktu_tanggapan = models.DateTimeField(null=True, blank=True)
    tenggat = models.DateTimeField("Tenggat tanggapan", null=True, blank=True)

    class Meta:
        ordering = ["-dibuat"]
        indexes = [models.Index(fields=["ke_domain", "status"])]
        verbose_name_plural = "notifikasi lintas sektor"

    @property
    def asal(self):
        return self.get_dari_domain_display() if self.dari_domain else "Sistem (otomatis)"

    @property
    def lewat_tenggat(self):
        """Belum ditanggapi dan sudah melewati tenggat."""
        from django.utils import timezone
        return bool(self.tenggat) and self.status in ("baru", "dibaca") and self.tenggat < timezone.now()


class UjiPrakiraan(models.Model):
    """Hasil backtest satu model pada satu sasaran (diganti tiap kali uji dijalankan). Dasar keputusan menampilkan prakiraan."""

    sasaran = models.CharField(max_length=30)
    tingkat = models.CharField(max_length=10, choices=TINGKAT)
    kode = models.CharField(max_length=4)
    nama_wilayah = models.CharField(max_length=80, blank=True)
    model = models.CharField(max_length=20)
    versi_protokol = models.CharField(max_length=10)
    dibuat = models.DateTimeField(auto_now_add=True)
    n_pasangan = models.PositiveIntegerField(default=0)
    n_asal = models.PositiveIntegerField(default=0)
    uji_awal = models.CharField(max_length=8, blank=True)      # 2024-W10
    uji_akhir = models.CharField(max_length=8, blank=True)
    wis = models.FloatField(null=True, blank=True)
    mae = models.FloatField(null=True, blank=True)
    cakupan80 = models.FloatField(null=True, blank=True)
    wis_relatif = models.FloatField(null=True, blank=True)      # terhadap pembanding terberat; < 1 berarti lebih baik
    pembanding_terberat = models.CharField(max_length=20, blank=True)
    per_horizon = models.JSONField(default=dict)
    lolos = models.BooleanField(default=False)
    alasan = models.CharField(max_length=160, blank=True)

    class Meta:
        indexes = [models.Index(fields=["sasaran", "kode", "model"])]
        verbose_name_plural = "uji prakiraan"


class Prakiraan(models.Model):
    """Prakiraan eksperimental (tidak ikut skor). Hanya model yang lolos uji yang menghasilkan baris."""

    sasaran = models.CharField(max_length=30)
    tingkat = models.CharField(max_length=10, choices=TINGKAT)
    kode = models.CharField(max_length=4)
    model = models.CharField(max_length=20)
    versi_protokol = models.CharField(max_length=10)
    dibuat = models.DateTimeField(auto_now_add=True)
    batas_tahun = models.PositiveSmallIntegerField()            # minggu amatan terakhir yang dipakai
    batas_minggu = models.PositiveSmallIntegerField()
    horizon = models.PositiveSmallIntegerField()
    tahun = models.PositiveSmallIntegerField()                  # minggu sasaran
    minggu = models.PositiveSmallIntegerField()
    median = models.FloatField()
    bawah80 = models.FloatField()
    atas80 = models.FloatField()
    bawah50 = models.FloatField()
    atas50 = models.FloatField()
    jejak = models.JSONField(default=dict)                      # parameter model, jumlah titik latih, kode versi

    class Meta:
        unique_together = [("sasaran", "kode", "model", "batas_tahun", "batas_minggu", "horizon")]
        verbose_name_plural = "prakiraan (eksperimental)"


class IzinSistem(models.Model):
    """Pemegang izin halus (tidak punya tabel): izin bernama "surveilans.izin_<kode>" dapat diberikan ke pengguna atau grup."""

    class Meta:
        managed = False
        default_permissions = ()
        permissions = [(f"izin_{k}", v) for k, v in __import__("surveilans.peran", fromlist=["IZIN"]).IZIN.items()]


class TinjauanMingguan(models.Model):
    """Catatan dan keputusan rapat tinjauan untuk satu minggu ISO dan mode data."""

    mode = models.CharField(max_length=10, choices=MODE_DATA)
    tahun = models.PositiveSmallIntegerField()
    minggu = models.PositiveSmallIntegerField()
    peserta = models.CharField(max_length=300, blank=True)
    catatan = models.TextField(max_length=3000, blank=True)
    keputusan = models.TextField(max_length=3000, blank=True)
    diperbarui_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    diperbarui = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("mode", "tahun", "minggu")]
        verbose_name_plural = "tinjauan mingguan"


class KomentarTemuan(models.Model):
    """Diskusi lintas sektor pada satu temuan (sinyal kab/kota dan minggu): wadah komunikasi yang terlihat semua pihak yang meninjau."""

    sinyal = models.ForeignKey(Sinyal, on_delete=models.CASCADE, related_name="komentar")
    pengguna = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    domain = models.CharField(max_length=12, choices=LAPISAN_CHOICES, blank=True)   # sektor penulis (kosong = analis lintas sektor)
    isi = models.TextField(max_length=1000)
    dibuat = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["dibuat"]
        verbose_name_plural = "komentar temuan"


class PemakaianHalaman(models.Model):
    """Hitungan kunjungan per halaman per hari. ANONIM: tidak menyimpan pengguna, alamat IP, atau parameter; hanya nama halaman dan tanggal.
    Dipakai untuk menilai menu mana yang benar-benar dipakai (Evaluasi surveilans)."""

    tanggal = models.DateField()
    halaman = models.CharField(max_length=40)
    jumlah = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("tanggal", "halaman")]
        verbose_name_plural = "pemakaian halaman"
