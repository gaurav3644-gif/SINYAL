"""Uji tampilan PM2.5 (pembanding validasi) di halaman detail wilayah. PM2.5 tidak boleh memengaruhi skor.
Jalankan: python manage.py test surveilans.test_pm25_tampilan
"""
import json
import re
from datetime import date

from django.contrib.auth.models import Group, User
from django.test import TestCase

from . import triangulasi as T
from .models import DataLingkungan, SelSkor, StasiunUdara, UdaraMingguan, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class Pm25TampilanTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        cls.a = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        cls.b = Wilayah.objects.create(kode="3201", nama="Kab. Bogor", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        cls.st = StasiunUdara.objects.create(sumber_id="open_meteo_cams", id_sumber="3273", nama="CAMS Kota Bandung",
                                             lat=-6.9, lon=107.6, wilayah=cls.a)
        for m, (rata, maks) in enumerate([(40.0, 90.0), (55.5, 120.0), (35.2, 80.0)], start=40):
            UdaraMingguan.objects.create(stasiun=cls.st, tahun=2026, minggu=m, rerata=rata, maks=maks, n_hari=7, n_jam=168)
        DataLingkungan.objects.create(wilayah=cls.a, tahun=2026, minggu=40, sumber_id="chirps_v3", curah_hujan_mm=10)
        u = User.objects.create_user("pm", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.user = u

    def setUp(self):
        self.client.force_login(self.user)

    def test_kartu_pm25_dan_data_grafik(self):
        r = self.client.get("/wilayah/3273/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "PM2.5, pembanding validasi")
        self.assertContains(r, "Tidak memengaruhi sektor bersinyal")
        self.assertContains(r, "keluaran model atmosfer")                 # peringatan: model, bukan pengukuran
        self.assertContains(r, 'id="grafik"')                       # PM2.5 = panel di grafik utama (sumbu X sama)
        data = json.loads(re.search(r'<script id="pm25-data" type="application/json">(.*?)</script>', r.content.decode(), re.S).group(1))
        s = data["seri"][0]
        self.assertEqual(s["y"], [40.0, 55.5, 35.2])
        self.assertEqual(s["maks"], [90.0, 120.0, 80.0])
        self.assertEqual(s["x"][0], date.fromisocalendar(2026, 40, 1).isoformat())
        self.assertEqual(s["terakhir"], "2026-W42")
        self.assertTrue(any("Open-Meteo" in l for l in data["lisensi"]))     # atribusi ikut tampil

    def test_wilayah_tanpa_pm25_menampilkan_keterangan(self):
        r = self.client.get("/wilayah/3201/")
        self.assertContains(r, "Belum ada data PM2.5 untuk wilayah ini")
        self.assertNotContains(r, 'id="grafik-pm25"')

    def test_stasiun_openaq_diberi_nama_stasiun(self):
        s2 = StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="9", nama="Dago", lat=-6.9, lon=107.6, wilayah=self.a)
        UdaraMingguan.objects.create(stasiun=s2, tahun=2026, minggu=41, rerata=30, maks=60, n_hari=7, n_jam=168)
        r = self.client.get("/wilayah/3273/")
        data = json.loads(re.search(r'<script id="pm25-data" type="application/json">(.*?)</script>', r.content.decode(), re.S).group(1))
        self.assertEqual({s["nama"] for s in data["seri"]}, {"Model CAMS (Open-Meteo)", "Stasiun Dago"})

    def test_pm25_tidak_mengubah_skor(self):
        SelSkor.objects.all().delete()
        T.hitung_ulang_semua()
        sebelum = sorted(SelSkor.objects.values_list("mode", "wilayah_id", "tahun", "minggu", "skor"))
        UdaraMingguan.objects.create(stasiun=self.st, tahun=2026, minggu=43, rerata=900, maks=3000, n_hari=7, n_jam=168)
        SelSkor.objects.all().delete()
        T.hitung_ulang_semua()
        sesudah = sorted(SelSkor.objects.values_list("mode", "wilayah_id", "tahun", "minggu", "skor"))
        self.assertEqual(sebelum, sesudah)

    def test_data_era5_tidak_ditumpuk_sebagai_batang_hujan(self):
        # seri ERA5 diberi nama yang memuat 'ERA5' agar halaman menggambarnya sebagai garis putus (bukan batang bertumpuk)
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=40, sumber_id="open_meteo_era5", curah_hujan_mm=12)
        r = self.client.get("/wilayah/3273/")
        self.assertContains(r, "ERA5")
        self.assertContains(r, "nama.includes('ERA5')")
