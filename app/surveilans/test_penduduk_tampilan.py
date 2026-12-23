"""Halaman kab/kota mengutamakan penduduk BPS; WorldPop hanya cadangan."""
from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import PendudukWilayah, SumberData, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class PendudukBpsTampilanTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        wp, bps = SumberData.objects.get(pk="worldpop_ppp"), SumberData.objects.get(pk="bps_penduduk")
        a = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        b = Wilayah.objects.create(kode="3201", nama="Kab. Bogor", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        PendudukWilayah.objects.create(wilayah=a, tahun=2020, jumlah=3566098, sumber=wp)
        PendudukWilayah.objects.create(wilayah=a, tahun=2020, jumlah=2444160, sumber=bps)
        PendudukWilayah.objects.create(wilayah=b, tahun=2020, jumlah=6549933, sumber=wp)
        u = User.objects.create_user("pb", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u

    def setUp(self):
        self.client.force_login(self.user)

    def test_bps_diutamakan_dan_tidak_disebut_perkiraan(self):
        r = self.client.get("/wilayah/3273/")
        self.assertContains(r, "2.444.160")
        self.assertNotContains(r, "3.566.098")
        self.assertContains(r, "2020, BPS")
        self.assertNotContains(r, "Perkiraan penduduk")
        self.assertContains(r, "Badan Pusat Statistik (BPS) 2020")

    def test_tanpa_bps_memakai_worldpop_sebagai_perkiraan(self):
        r = self.client.get("/wilayah/3201/")
        self.assertContains(r, "Perkiraan penduduk")
        self.assertContains(r, "6.549.933")
        self.assertContains(r, "WorldPop")
