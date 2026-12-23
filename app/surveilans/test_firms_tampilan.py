"""Titik panas FIRMS tampil di halaman kab/kota dengan pengakuan (acknowledgement) NASA."""
from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import PeriodeLaporan, SumberData, TitikPanasMingguan, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class TitikPanasTampilanTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        s = SumberData.objects.get(pk="firms_viirs")
        cls.w = Wilayah.objects.create(kode="1471", nama="Kota Pekanbaru", jenis="Kota", provinsi="Riau", geojson=GEO)
        cls.k = Wilayah.objects.create(kode="1472", nama="Kota Dumai", jenis="Kota", provinsi="Riau", geojson=GEO)
        for minggu, n in ((44, 7), (45, 5), (46, 3), (47, 2)):
            TitikPanasMingguan.objects.create(wilayah=cls.w, tahun=2026, minggu=minggu, jumlah=n, frp_total=n * 2.0, sumber=s)
            PeriodeLaporan.objects.create(sumber=s, penyakit="", tahun=2026, minggu=minggu, jumlah_baris=1)
        TitikPanasMingguan.objects.create(wilayah=cls.w, tahun=2026, minggu=40, jumlah=100, sumber=s)   # di luar 4 minggu terakhir
        u = User.objects.create_user("tp", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u

    def setUp(self):
        self.client.force_login(self.user)

    def test_jumlah_empat_minggu_terakhir_dan_pengakuan(self):
        r = self.client.get("/wilayah/1471/")
        self.assertContains(r, "Titik panas (NASA FIRMS)")
        self.assertContains(r, "<b>17</b> titik")             # 7+5+3+2; minggu 40 tidak dihitung
        self.assertContains(r, "sampai 2026-W47")
        self.assertContains(r, 'id="grafik"')                 # titik panas = panel di grafik utama
        self.assertContains(r, "titik-data")
        self.assertContains(r, "We acknowledge the use of data")

    def test_kab_kota_tanpa_titik_menampilkan_nol_setelah_ada_penarikan(self):
        self.assertContains(self.client.get("/wilayah/1472/"), "<b>0</b> titik")

    def test_belum_pernah_ditarik_tidak_menampilkan_baris(self):
        PeriodeLaporan.objects.all().delete()
        self.assertNotContains(self.client.get("/wilayah/1471/"), "Titik panas (NASA FIRMS)")
