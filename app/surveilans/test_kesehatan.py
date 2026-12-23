"""Kesehatan konektor: sehat, dengan catatan, atau perlu perhatian; spanduk; perintah pemantauan."""
from datetime import date, timedelta
from io import StringIO

from django.contrib.auth.models import Group, User
from django.core.cache import cache
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from . import kesehatan as K
from .models import TarikanData
from .peran import VIEWER

SEKARANG = timezone.now()


def minggu_label(hari_lalu):
    t, m, _ = (date.today() - timedelta(days=hari_lalu)).isocalendar()
    return f"{t}-W{m:02d}"


def tarikan(konektor, status="berhasil", hari_lalu=1, data_akhir=None):
    t = TarikanData.objects.create(konektor=konektor, status=status)
    waktu = SEKARANG - timedelta(days=hari_lalu)
    TarikanData.objects.filter(pk=t.pk).update(mulai=waktu, selesai=waktu, data_akhir=data_akhir if data_akhir is not None else minggu_label(hari_lalu + 7))
    return t


class LagTest(SimpleTestCase):
    def test_bentuk_label_data(self):
        self.assertEqual(K.lag_data("2026-W43", date(2026, 12, 1)), 5)
        self.assertEqual(K.lag_data("2026-09", date(2026, 12, 1)), 8)        # bulanan: dari akhir September
        self.assertIsNone(K.lag_data("2020", date(2026, 12, 1)))             # tahunan: tidak diperiksa
        self.assertIsNone(K.lag_data("", date(2026, 12, 1)))
        self.assertIsNone(K.lag_data("2026-W99", date(2026, 12, 1)))


class KesehatanTest(TestCase):
    def setUp(self):
        cache.clear()

    def test_belum_pernah_adalah_catatan_bukan_perhatian(self):
        d = K.kesehatan_konektor("who_fluid")
        self.assertEqual((d["status"], d["tingkat"]), ("belum pernah", "catatan"))

    def test_sehat_bila_baru_ditarik_dan_data_cukup_baru(self):
        tarikan("who_fluid", hari_lalu=2)
        d = K.kesehatan_konektor("who_fluid")
        self.assertEqual((d["status"], d["tingkat"], d["alasan"]), ("sehat", "baik", []))

    def test_tarikan_terlalu_lama_perlu_perhatian(self):
        tarikan("who_fluid", hari_lalu=15)
        d = K.kesehatan_konektor("who_fluid")
        self.assertEqual(d["tingkat"], "perhatian")
        self.assertIn("15 hari lalu", " ".join(d["alasan"]))

    def test_data_tertinggal_perlu_perhatian_walau_tarikan_baru(self):
        tarikan("sentinel_pkm", hari_lalu=1, data_akhir=minggu_label(70))      # batas 4 minggu
        d = K.kesehatan_konektor("sentinel_pkm")
        self.assertEqual(d["tingkat"], "perhatian")
        self.assertIn("tertinggal", " ".join(d["alasan"]))

    def test_gagal_tiga_kali_berturut_turut(self):
        tarikan("chirps", "berhasil", hari_lalu=6)
        for h in (3, 2, 1):
            tarikan("chirps", "gagal", hari_lalu=h)
        d = K.kesehatan_konektor("chirps")
        self.assertEqual((d["tingkat"], d["gagal_beruntun"]), ("perhatian", 3))

    def test_gagal_sekali_hanya_catatan(self):
        tarikan("chirps", "berhasil", hari_lalu=3)
        tarikan("chirps", "gagal", hari_lalu=1)
        d = K.kesehatan_konektor("chirps")
        self.assertEqual((d["tingkat"], d["gagal_beruntun"]), ("catatan", 1))

    def test_sebagian_adalah_catatan(self):
        tarikan("sentinel_rs", "sebagian", hari_lalu=2)
        self.assertEqual(K.kesehatan_konektor("sentinel_rs")["tingkat"], "catatan")

    def test_konektor_tanpa_kunci_tidak_aktif_bukan_rusak(self):
        with override_settings(FIRMS_MAP_KEY="", DHIS2_URL="", DHIS2_TOKEN=""):
            self.assertEqual(K.kesehatan_konektor("firms")["status"], "tidak aktif")
            self.assertEqual(K.kesehatan_konektor("dhis2")["status"], "tidak aktif")

    def test_sumber_statis_tidak_dinilai_basi(self):
        tarikan("worldpop", hari_lalu=400, data_akhir="2020")
        self.assertEqual(K.kesehatan_konektor("worldpop")["tingkat"], "baik")


class TampilanTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        u = User.objects.create_user("kes", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u

    def setUp(self):
        cache.clear()
        self.client.force_login(self.user)

    def test_spanduk_muncul_saat_ada_yang_perlu_perhatian(self):
        tarikan("who_fluid", hari_lalu=20)
        r = self.client.get("/beranda/")
        self.assertContains(r, "Data perlu perhatian")
        self.assertContains(r, "Lihat Sumber publik")

    def test_tanpa_masalah_tidak_ada_spanduk(self):
        for k in ("who_fluid",):
            tarikan(k, hari_lalu=2)
        r = self.client.get("/beranda/")
        self.assertNotContains(r, "Data perlu perhatian")      # sumber lain 'belum pernah' hanya catatan

    @override_settings(DB_PERAN="sintetis")
    def test_basis_data_sintetis_tidak_menampilkan_spanduk(self):
        tarikan("who_fluid", hari_lalu=20)
        self.assertNotContains(self.client.get("/beranda/"), "Data perlu perhatian")

    def test_halaman_sumber_publik_memuat_kolom_kesehatan(self):
        tarikan("who_fluid", hari_lalu=20)
        r = self.client.get("/sumber-publik/")
        self.assertContains(r, "Kesehatan")
        self.assertContains(r, "kes-perhatian")
        self.assertNotContains(r, "Data perlu perhatian")       # tidak dobel di halaman yang sama

    def test_perintah_mengembalikan_kode_keluar_1_bila_ada_perhatian(self):
        tarikan("who_fluid", hari_lalu=20)
        with self.assertRaises(SystemExit) as c:
            call_command("kesehatan_konektor", stdout=StringIO())
        self.assertEqual(c.exception.code, 1)

    def test_perintah_selesai_normal_bila_tidak_ada_perhatian(self):
        tarikan("who_fluid", hari_lalu=2)
        keluar = StringIO()
        call_command("kesehatan_konektor", stdout=keluar)
        self.assertIn("sehat", keluar.getvalue())
