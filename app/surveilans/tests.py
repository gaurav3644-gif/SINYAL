"""Uji logika sinyal/skor triangulasi, validasi unggahan, dan hak akses peran.
Jalankan: python manage.py test surveilans
"""
from datetime import date

from django.contrib.auth.models import Group, User
from django.test import TestCase

from . import triangulasi as T
from .models import AuditLog, DataHewan, DataLingkungan, DataManusia, SelSkor, Sinyal, SumberData, Wilayah
from .peran import ADMIN_ANALIS, INPUT_DATA, VIEWER
from .sumber import pastikan_sumber
from .validasi import DITOLAK, LOLOS, PERINGATAN, buat_unggahan, impor_unggahan, validasi_csv

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
HARI_INI = date(2026, 10, 15)


def o(t, m):
    return T.senin(t, m)


class SetupMixin:
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        cls.a = Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        cls.b = Wilayah.objects.create(kode="3271", nama="Kota B", jenis="Kota", provinsi="Uji", geojson=GEO)
        cls.c = Wilayah.objects.create(kode="3602", nama="Kab. C", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        cls.a.tetangga.add(cls.b)  # A-B bertetangga, C terpisah


# ------------------------------------------------------------------ logika sinyal
class SinyalManusiaTest(TestCase):
    def test_baseline_historis_mean_plus_2sd(self):
        seri = {}
        for y in (2023, 2024, 2025):
            for m in range(36, 41):
                seri[o(y, m)] = 100
        seri[o(2026, 38)] = 101
        ambang, metode = T.ambang_manusia(seri, o(2026, 38))
        self.assertEqual(metode, "historis rata-rata+2SD")
        self.assertAlmostEqual(ambang, 100.0)  # SD = 0
        self.assertTrue(T.sinyal_manusia(seri, o(2026, 38))["aktif"])
        seri[o(2026, 38)] = 100
        self.assertFalse(T.sinyal_manusia(seri, o(2026, 38))["aktif"])

    def test_historis_butuh_dua_tahun_lalu_cadangan_tren_4_minggu(self):
        seri = {o(2025, m): 100 for m in range(36, 41)}  # hanya 1 tahun
        for m in range(34, 38):
            seri[o(2026, m)] = 20
        seri[o(2026, 38)] = 31  # > 1.5 x 20
        hsl = T.sinyal_manusia(seri, o(2026, 38))
        self.assertEqual(hsl["metode"], "tren 4 minggu +50%")
        self.assertEqual(hsl["ambang"], 30.0)
        self.assertTrue(hsl["aktif"])
        seri[o(2026, 38)] = 30  # tepat 50% -> tidak aktif (harus melebihi)
        self.assertFalse(T.sinyal_manusia(seri, o(2026, 38))["aktif"])

    def test_minimum_kasus_mencegah_sinyal_angka_kecil(self):
        seri = {o(2026, m): 1 for m in range(34, 38)}
        seri[o(2026, 38)] = 4  # 4 > 1.5 tapi < MIN_KASUS
        self.assertFalse(T.sinyal_manusia(seri, o(2026, 38))["aktif"])

    def test_minggu_tanpa_laporan_bukan_nol(self):
        seri = {o(2026, m): 20 for m in range(34, 38)}
        self.assertIsNone(T.sinyal_manusia(seri, o(2026, 38)))
        seri2 = {o(2026, 36): 20, o(2026, 37): 20, o(2026, 38): 100}  # hanya 2 minggu trailing
        self.assertEqual(T.sinyal_manusia(seri2, o(2026, 38))["metode"], "baseline belum cukup")


class SinyalLingkunganTest(TestCase):
    def test_anomali_lebih_dari_1_5_sd(self):
        seri = {}
        for y in (2023, 2024, 2025):
            for i, m in enumerate(range(36, 41)):
                seri[o(y, m)] = 50 + (i % 2) * 10  # mean ~54, sd ~5
        seri[o(2026, 38)] = 80
        h = T.sinyal_lingkungan(seri, o(2026, 38))
        self.assertTrue(h["aktif"])
        self.assertGreater(h["z"], 1.5)
        seri[o(2026, 38)] = 56
        self.assertFalse(T.sinyal_lingkungan(seri, o(2026, 38))["aktif"])
        seri[o(2026, 38)] = 30  # anomali ke bawah juga dihitung
        self.assertTrue(T.sinyal_lingkungan(seri, o(2026, 38))["aktif"])

    def test_riwayat_belum_cukup(self):
        self.assertEqual(T.sinyal_lingkungan({o(2026, 38): 10}, o(2026, 38))["metode"], "riwayat belum cukup")


class SkorTriangulasiTest(SetupMixin, TestCase):
    def _hewan(self, wil, t, m, mati=0, lab=None):
        DataHewan.objects.create(wilayah=wil, tahun=t, minggu=m, sumber_id="isikhnas", spesies="unggas",
                                 jumlah_mati_mendadak=mati, lab_positif=lab)

    def _sel(self, wil, t, m):
        return SelSkor.objects.get(mode="publik", wilayah=wil, tahun=t, minggu=m)

    def test_hewan_tetangga_dan_jendela_2_minggu(self):
        self._hewan(self.b, 2026, 30, mati=50)       # tetangga A
        self._hewan(self.c, 2026, 30, mati=0)        # nol: dilaporkan tapi tidak ada kejadian
        T.hitung_ulang_semua()
        # Data hanya W30 -> sel dihitung untuk W30 saja; tambahkan data lingkungan agar rentang meluas
        for m in range(26, 35):
            DataLingkungan.objects.create(wilayah=self.c, tahun=2026, minggu=m, sumber_id="chirps", curah_hujan_mm=10)
        T.hitung_ulang_semua()
        self.assertTrue(self._sel(self.a, 2026, 30).hewan_aktif)   # tetangga
        self.assertTrue(self._sel(self.a, 2026, 32).hewan_aktif)   # +2 minggu
        self.assertTrue(self._sel(self.a, 2026, 28).hewan_aktif)   # -2 minggu
        self.assertFalse(self._sel(self.a, 2026, 33).hewan_aktif)  # +3 minggu
        self.assertFalse(self._sel(self.c, 2026, 30).hewan_aktif)  # bukan tetangga, laporan nol
        self.assertTrue(self._sel(self.c, 2026, 30).ada_data_hewan)

    def test_lab_positif_saja_mengaktifkan_hewan(self):
        self._hewan(self.c, 2026, 30, mati=0, lab=1)
        T.hitung_ulang_semua()
        self.assertTrue(self._sel(self.c, 2026, 30).hewan_aktif)

    def test_skor_3_dan_sinyal_dibuat_status_dipertahankan(self):
        for y in (2023, 2024, 2025):
            for m in range(36, 41):
                DataManusia.objects.create(wilayah=self.a, tahun=y, minggu=m, sumber_id="skdr", jumlah_ili=100 + m % 3)
                DataLingkungan.objects.create(wilayah=self.a, tahun=y, minggu=m, sumber_id="chirps",
                                              curah_hujan_mm=40 + (m % 2) * 5)
        DataManusia.objects.create(wilayah=self.a, tahun=2026, minggu=38, sumber_id="skdr", jumlah_ili=200)
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=38, sumber_id="chirps", curah_hujan_mm=150)
        self._hewan(self.a, 2026, 37, mati=100)
        T.hitung_ulang_semua()
        sel = self._sel(self.a, 2026, 38)
        self.assertEqual(sel.skor, 3)
        self.assertEqual(sel.kategori, "Prioritas")
        self.assertTrue(sel.alasan["manusia"] and sel.alasan["hewan"] and sel.alasan["lingkungan"])
        s = Sinyal.objects.get(mode="publik", wilayah=self.a, tahun=2026, minggu=38)
        s.status, s.catatan = "diteruskan", "Diteruskan ke Dinkes"
        s.save()
        T.hitung_ulang_semua()  # hitung ulang tidak menghapus status analis
        s.refresh_from_db()
        self.assertEqual(s.status, "diteruskan")
        self.assertEqual(Sinyal.objects.filter(mode="publik", wilayah=self.a, tahun=2026, minggu=38).count(), 1)
        # Kota B: hewan aktif (tetangga) tapi tanpa data manusia/lingkungan -> skor 1
        self.assertEqual(self._sel(self.b, 2026, 38).skor, 1)
        self.assertFalse(self._sel(self.b, 2026, 38).ada_data_manusia)


# ------------------------------------------------------------------ validasi
class ValidasiTest(SetupMixin, TestCase):
    def v(self, sumber, teks):
        return validasi_csv(sumber, teks.encode(), hari_ini=HARI_INI)

    def test_kasus_validasi_skdr(self):
        csv = ("kode_kab,tahun,minggu_epid,kasus_ili\n"
               "3201,2026,40,50\n"          # 2 lolos
               "32.71,2026,40,30\n"         # 3 lolos (kode bertitik dinormalisasi)
               "3299,2026,40,10\n"          # 4 kode tidak dikenal
               "3201,2026,54,10\n"          # 5 minggu di luar rentang
               "3201,2027,2,10\n"           # 6 masa depan
               "3602,2026,40,-1\n"          # 7 negatif
               "3602,2026,39,abc\n"         # 8 bukan angka
               "3201,2026,40,55\n")         # 9 duplikat baris 2
        h = {r["baris"]: r for r in self.v("skdr", csv)}
        self.assertEqual(h[2]["status"], LOLOS)
        self.assertEqual(h[3]["status"], LOLOS)
        self.assertEqual(h[3]["data"]["kode_wilayah"], "3271")
        for b in (4, 5, 6, 7, 8, 9):
            self.assertEqual(h[b]["status"], DITOLAK, b)
        self.assertIn("tidak dikenal", h[4]["pesan"][0])
        self.assertIn("di luar rentang", h[5]["pesan"][0])
        self.assertIn("masa depan", h[6]["pesan"][0])
        self.assertIn("negatif", h[7]["pesan"][0])
        self.assertIn("bukan angka", h[8]["pesan"][0])
        self.assertIn("Duplikat", h[9]["pesan"][0])

    def test_minggu_53_hanya_tahun_tertentu(self):
        h = self.v("skdr", "kode_kab,tahun,minggu_epid,kasus_ili\n3201,2020,53,5\n3201,2021,53,5\n")
        self.assertEqual([r["status"] for r in h], [LOLOS, DITOLAK])

    def test_lonjakan_10x_dalam_file_dan_db(self):
        h = self.v("skdr", "kode_kab,tahun,minggu_epid,kasus_ili\n3201,2026,30,10\n3201,2026,31,100\n3201,2026,32,105\n")
        self.assertEqual([r["status"] for r in h], [LOLOS, PERINGATAN, LOLOS])
        self.assertIn("Lonjakan", h[1]["pesan"][0])
        DataManusia.objects.create(wilayah=self.c, tahun=2026, minggu=30, sumber_id="skdr", jumlah_ili=3)
        h = self.v("skdr", "kode_kab,tahun,minggu_epid,kasus_ili\n3602,2026,31,40\n3602,2026,30,3\n")
        self.assertEqual(h[0]["status"], PERINGATAN)  # 3 -> 40 dari DB/file
        self.assertTrue(any("ditimpa" in p for p in h[1]["pesan"]))  # data lama ditimpa

    def test_kenaikan_dari_kecil_tidak_dianggap_lonjakan(self):
        h = self.v("skdr", "kode_kab,tahun,minggu_epid,kasus_ili\n3201,2026,30,1\n3201,2026,31,10\n")
        self.assertEqual(h[1]["status"], LOLOS)  # 10x tetapi selisih < 10

    def test_hewan_positif_melebihi_sampel_dan_spesies(self):
        csv = ("kode_wilayah,tahun,minggu,spesies,jumlah_sakit,jumlah_mati_mendadak,sampel_diperiksa,lab_positif\n"
               "3201,2026,30,ayam,5,1,3,4\n3201,2026,30,sapi,1,0,,\n3201,2026,31,itik,2,0,,\n")
        h = self.v("isikhnas", csv)
        self.assertEqual(h[0]["status"], DITOLAK)
        self.assertEqual(h[1]["status"], DITOLAK)
        self.assertEqual(h[2]["status"], LOLOS)
        self.assertEqual(h[2]["data"]["spesies"], "unggas")

    def test_kolom_wajib_hilang(self):
        from .validasi import KesalahanFile
        with self.assertRaises(KesalahanFile):
            self.v("skdr", "kode,tahun,minggu,kasus_ili\n3201,2026,30,1\n")

    def test_pemisah_titik_koma_dan_impor_upsert(self):
        u = buat_unggahan("chirps", "x.csv", b"kode_wilayah;tahun;minggu;curah_hujan_mm\n3201;2026;30;12,5\n3999;2026;30;1\n",
                          hari_ini=HARI_INI)
        self.assertEqual((u.jumlah_lolos, u.jumlah_ditolak), (1, 1))
        self.assertEqual(impor_unggahan(u), {"baru": 1, "diperbarui": 0})
        self.assertEqual(DataLingkungan.objects.get().curah_hujan_mm, 12.5)
        u2 = buat_unggahan("chirps", "y.csv", b"kode_wilayah,tahun,minggu,curah_hujan_mm\n3201,2026,30,20\n", hari_ini=HARI_INI)
        self.assertEqual(u2.jumlah_peringatan, 1)
        self.assertEqual(impor_unggahan(u2), {"baru": 0, "diperbarui": 1})
        self.assertEqual(DataLingkungan.objects.get().curah_hujan_mm, 20)
        with self.assertRaises(ValueError):
            impor_unggahan(u2)  # tidak bisa diimpor dua kali


# ------------------------------------------------------------------ peran & audit
class PeranTest(SetupMixin, TestCase):
    def setUp(self):
        for g in (ADMIN_ANALIS, VIEWER, INPUT_DATA):
            Group.objects.get_or_create(name=g)
        self.analis = User.objects.create_user("an", password="x-Uji-12345")
        self.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))
        self.viewer = User.objects.create_user("vi", password="x-Uji-12345")
        self.viewer.groups.add(Group.objects.get(name=VIEWER))
        self.petugas = User.objects.create_user("pe", password="x-Uji-12345")
        self.petugas.groups.add(Group.objects.get(name=INPUT_DATA))
        SelSkor.objects.create(wilayah=self.a, tahun=2026, minggu=38, skor=2, mode="publik")
        self.s = Sinyal.objects.create(wilayah=self.a, tahun=2026, minggu=38, mode="publik")

    def test_harus_login(self):
        # "/" adalah beranda publik tanpa data; semua halaman dan endpoint data tetap wajib login
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertTemplateUsed(r, "surveilans/beranda.html")
        self.assertNotContains(r, "Kab. A")
        r2 = self.client.get("/beranda/")                       # beranda juga publik dan tanpa data
        self.assertEqual(r2.status_code, 200)
        self.assertTemplateUsed(r2, "surveilans/beranda.html")
        self.assertContains(r2, "Masuk ke dasbor")
        for url in ("/peta/data/", "/peta/geo/", "/sinyal/", "/kelengkapan/", "/sumber-publik/", "/tentang/"):
            self.assertEqual(self.client.get(url).status_code, 302, url)
        self.assertEqual(self.client.get("/api/v1/sel/").status_code, 403)

    def test_beranda_untuk_pengguna_masuk_menampilkan_tombol_dashboard(self):
        self.client.force_login(self.viewer)
        r = self.client.get("/beranda/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Buka dasbor")
        self.assertNotContains(r, "Masuk ke dasbor")
        self.assertContains(self.client.get("/"), "Peta sinyal")      # "/" tetap peta untuk yang sudah masuk

    def test_viewer_baca_saja(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/sinyal/").status_code, 200)
        self.assertEqual(self.client.post(f"/sinyal/{self.s.pk}/status/", {"status": "ditinjau"}).status_code, 403)
        self.assertEqual(self.client.get("/unggah/").status_code, 403)
        self.assertEqual(self.client.get("/audit/").status_code, 403)

    def test_petugas_bisa_unggah_tidak_bisa_ubah_status(self):
        self.client.force_login(self.petugas)
        self.assertEqual(self.client.get("/unggah/").status_code, 200)
        self.assertEqual(self.client.post(f"/sinyal/{self.s.pk}/status/", {"status": "ditinjau"}).status_code, 403)

    def test_analis_ubah_status_tercatat_di_audit(self):
        self.client.force_login(self.analis)
        r = self.client.post(f"/sinyal/{self.s.pk}/status/", {"status": "diteruskan", "catatan": "ke Dinkes"})
        self.assertEqual(r.status_code, 200)
        self.s.refresh_from_db()
        self.assertEqual((self.s.status, self.s.catatan, self.s.diperbarui_oleh), ("diteruskan", "ke Dinkes", self.analis))
        log = AuditLog.objects.filter(aksi="ubah_status_sinyal").get()
        self.assertEqual(log.detail["lama"]["status"], "baru")
        with self.assertRaises(ValueError):
            log.save()  # append-only

    def test_tanpa_banner_catatan_sintetis_hanya_di_metode(self):
        self.client.force_login(self.viewer)
        self.assertNotContains(self.client.get("/sinyal/"), "SINTETIS")
        self.assertNotContains(self.client.get("/tentang/"), "data contoh sintetis")
        DataManusia.objects.create(wilayah=self.a, tahun=2026, minggu=30, sumber_id="skdr", jumlah_ili=1, is_sintetis=True)
        self.assertNotContains(self.client.get("/sinyal/"), "SINTETIS")   # tidak ada banner; hanya pilihan mode
        self.assertContains(self.client.get("/tentang/"), "data contoh sintetis")

    def test_ekspor_csv_aman_dari_formula_injection(self):
        self.s.catatan = "=HYPERLINK(1)"
        self.s.save()
        self.client.force_login(self.viewer)
        r = self.client.get("/ekspor/?format=csv&jenis=sinyal")
        self.assertEqual(r.status_code, 200)
        self.assertIn("'=HYPERLINK(1)", r.content.decode("utf-8-sig"))
        self.assertIn("\r\ntidak,publik,3201", r.content.decode("utf-8-sig"))  # kolom data_sintetis dari DB


class AlurUnggahViewTest(SetupMixin, TestCase):
    def test_unggah_validasi_impor_lewat_view(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        g, _ = Group.objects.get_or_create(name=INPUT_DATA)
        u = User.objects.create_user("pe2", password="x-Uji-12345")
        u.groups.add(g)
        self.client.force_login(u)
        f = SimpleUploadedFile("skdr.csv", b"kode_kab,tahun,minggu_epid,kasus_ili\n3201,2026,30,50\n3299,2026,30,1\n")
        r = self.client.post("/unggah/", {"sumber": "skdr", "file": f})
        self.assertEqual(r.status_code, 302)
        pk = int(r["Location"].rstrip("/").split("/")[-1])
        self.assertContains(self.client.get(f"/unggah/{pk}/"), "tidak dikenal")
        r = self.client.post(f"/unggah/{pk}/impor/", {"aksi": "impor"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(DataManusia.objects.get().jumlah_ili, 50)
        self.assertTrue(SelSkor.objects.filter(wilayah=self.a, tahun=2026, minggu=30).exists())
        self.assertTrue({"unggah_validasi", "unggah_impor"} <= set(AuditLog.objects.values_list("aksi", flat=True)))
        bukan_csv = SimpleUploadedFile("x.xlsx", b"abc")
        self.client.post("/unggah/", {"sumber": "skdr", "file": bukan_csv})
        self.assertEqual(DataManusia.objects.count(), 1)
