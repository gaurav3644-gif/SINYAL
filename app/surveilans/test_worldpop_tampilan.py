"""Penduduk WorldPop tampil di halaman kab/kota lengkap dengan atribusi, dan muncul di halaman Sumber publik."""
from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import PendudukWilayah, SumberData, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class PendudukTampilanTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        cls.w = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        cls.k = Wilayah.objects.create(kode="3274", nama="Kota Cirebon", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        PendudukWilayah.objects.create(wilayah=cls.w, tahun=2020, jumlah=2478000, sumber=SumberData.objects.get(pk="worldpop_ppp"))
        u = User.objects.create_user("pd", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u

    def setUp(self):
        self.client.force_login(self.user)

    def test_penduduk_dan_atribusi_tampil(self):
        r = self.client.get("/wilayah/3273/")
        self.assertContains(r, "Perkiraan penduduk")
        self.assertContains(r, "2.478.000")
        self.assertContains(r, "CC BY 4.0")
        self.assertContains(r, "bukan angka resmi BPS")

    def test_tanpa_data_penduduk_tidak_menampilkan_barisnya(self):
        self.assertNotContains(self.client.get("/wilayah/3274/"), "Perkiraan penduduk")

    def test_sumber_publik_memuat_konektor_worldpop(self):
        r = self.client.get("/sumber-publik/")
        self.assertContains(r, "WorldPop")
        self.assertContains(r, "CC BY 4.0")
