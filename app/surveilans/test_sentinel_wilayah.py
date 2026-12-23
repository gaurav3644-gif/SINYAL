"""Halaman kab/kota yang bukan lokasi sentinel: catatan jelas dan daftar lokasi sentinel di provinsinya."""
from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import DataManusia, SumberData, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class SentinelWilayahTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        sen = SumberData.objects.get(pk="sentinel_pkm")
        cls.ada = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        cls.tidak = Wilayah.objects.create(kode="3217", nama="Kab. Bandung Barat", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        cls.lain = Wilayah.objects.create(kode="3374", nama="Kota Semarang", jenis="Kota", provinsi="Jawa Tengah", geojson=GEO)
        for w in (cls.ada, cls.lain):
            DataManusia.objects.create(wilayah=w, tahun=2026, minggu=10, jumlah_ili=12, sumber=sen, is_sintetis=False)
        u = User.objects.create_user("sw", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u

    def setUp(self):
        self.client.force_login(self.user)

    def test_bukan_lokasi_sentinel_diberi_catatan_dan_lokasi_di_provinsi_yang_sama(self):
        r = self.client.get("/wilayah/3217/")
        self.assertContains(r, "Bukan lokasi sentinel ILI/SARI")
        self.assertContains(r, 'href="/wilayah/3273/"')          # Kota Bandung: sentinel di Jawa Barat
        self.assertNotContains(r, 'href="/wilayah/3374/"')       # provinsi lain tidak disebut

    def test_lokasi_sentinel_tanpa_catatan(self):
        r = self.client.get("/wilayah/3273/")
        self.assertNotContains(r, "Bukan lokasi sentinel ILI/SARI")
