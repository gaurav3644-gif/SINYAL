"""Uji pencarian kota/kabupaten pada daftar sinyal (menggantikan dropdown wilayah).
Jalankan: python manage.py test surveilans.test_sinyal_cari
"""
from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import SelSkor, Sinyal, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class CariSinyalTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        data = [("3273", "Kota Bandung", "Jawa Barat"), ("3201", "Kab. Bogor", "Jawa Barat"), ("6271", "Kota Palangkaraya", "Kalimantan Tengah")]
        for kode, nama, prov in data:
            w = Wilayah.objects.create(kode=kode, nama=nama, jenis="Kota", provinsi=prov, geojson=GEO)
            SelSkor.objects.create(wilayah=w, tahun=2026, minggu=38, skor=2, mode="publik")
            Sinyal.objects.create(wilayah=w, tahun=2026, minggu=38, mode="publik")
        u = User.objects.create_user("cari", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.u = u

    def setUp(self):
        self.client.force_login(self.u)

    def nama(self, **params):
        r = self.client.get("/sinyal/", params, headers={"HX-Request": "true"})
        self.assertEqual(r.status_code, 200)
        return r.content.decode()

    def test_cari_nama_tanpa_peduli_huruf_besar(self):
        h = self.nama(q="bandung")
        self.assertIn("Kota Bandung", h)
        self.assertNotIn("Kab. Bogor", h)
        self.assertNotIn("Palangkaraya", h)

    def test_cari_provinsi(self):
        h = self.nama(q="jawa barat")
        self.assertIn("Kota Bandung", h)
        self.assertIn("Kab. Bogor", h)
        self.assertNotIn("Palangkaraya", h)

    def test_cari_awalan_kode(self):
        h = self.nama(q="62")
        self.assertIn("Palangkaraya", h)
        self.assertNotIn("Bandung", h)

    def test_tanpa_hasil_menampilkan_keterangan(self):
        self.assertIn("Tidak ada sinyal untuk filter ini", self.nama(q="zzzz"))

    def test_kosong_menampilkan_semua(self):
        h = self.nama(q="")
        self.assertIn("Bandung", h)
        self.assertIn("Bogor", h)
        self.assertIn("Palangkaraya", h)

    def test_param_wilayah_lama_tetap_berfungsi_dan_digabung_dengan_cari(self):
        self.assertNotIn("Bogor", self.nama(wilayah="3273"))
        h = self.nama(wilayah="3273", q="bogor")      # gabungan filter: tidak ada yang cocok
        self.assertIn("Tidak ada sinyal", h)

    def test_halaman_penuh_memuat_kotak_cari_dan_daftar_saran(self):
        r = self.client.get("/sinyal/?q=bandung")
        self.assertContains(r, 'name="q"')
        self.assertContains(r, 'value="bandung"')
        self.assertContains(r, '<datalist id="daftar-wilayah">')
        self.assertContains(r, '<option value="Kota Palangkaraya">')
        self.assertNotContains(r, 'name="wilayah"><option')                    # dropdown wilayah sudah diganti

    def test_input_berbahaya_di_escape(self):
        r = self.client.get("/sinyal/", {"q": '"><script>alert(1)</script>'})
        self.assertNotContains(r, "<script>alert(1)</script>")
