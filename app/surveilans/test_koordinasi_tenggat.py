"""Uji pesan terstruktur, tenggat, status selesai, dan halaman awal pengguna sektor."""
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Notifikasi, ProfilKoordinasi, Sinyal, Wilayah
from .peran import ADMIN_ANALIS

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class TenggatSelesaiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        cls.s = Sinyal.objects.create(mode="sintetis", wilayah=cls.a, tahun=2026, minggu=40)
        cls.analis = User.objects.create_user("an", password="x")
        cls.analis.groups.add(Group.objects.create(name=ADMIN_ANALIS))
        cls.manusia = User.objects.create_user("m", password="x")
        ProfilKoordinasi.objects.create(pengguna=cls.manusia, domain="manusia")
        cls.hewan = User.objects.create_user("h", password="x")
        ProfilKoordinasi.objects.create(pengguna=cls.hewan, domain="hewan")
        cls.luar = User.objects.create_user("l", password="x")
        ProfilKoordinasi.objects.create(pengguna=cls.luar, domain="lingkungan")

    def kirim(self, user=None, **data):
        self.client.force_login(user or self.manusia)
        d = {"ke": ["hewan"], "terlihat": "ILI naik dua minggu", "diminta": "Cek kematian unggas"}
        d.update(data)
        return self.client.post(reverse("notifikasi_kirim", args=[self.s.pk]), d)

    def test_pesan_terstruktur_dan_tenggat_bawaan_48_jam(self):
        self.kirim()
        n = Notifikasi.objects.get()
        self.assertIn("Yang terlihat: ILI naik dua minggu", n.pesan)
        self.assertIn("Yang diminta: Cek kematian unggas", n.pesan)
        selisih = n.tenggat - n.dibuat
        self.assertAlmostEqual(selisih.total_seconds(), 48 * 3600, delta=60)

    def test_tenggat_dipilih_dan_nilai_aneh_jatuh_ke_bawaan(self):
        self.kirim(tenggat_jam="24")
        self.assertAlmostEqual((Notifikasi.objects.get().tenggat - Notifikasi.objects.get().dibuat).total_seconds(), 24 * 3600, delta=60)
        Notifikasi.objects.all().delete()
        self.kirim(tenggat_jam="9999")
        self.assertAlmostEqual((Notifikasi.objects.get().tenggat - Notifikasi.objects.get().dibuat).total_seconds(), 48 * 3600, delta=60)

    def test_wajib_isi_yang_terlihat_dan_yang_diminta(self):
        self.kirim(diminta="")
        self.assertEqual(Notifikasi.objects.count(), 0)
        self.kirim(terlihat="")
        self.assertEqual(Notifikasi.objects.count(), 0)

    def test_lewat_tenggat_tampil_dan_terhitung(self):
        self.kirim()
        Notifikasi.objects.update(tenggat=timezone.now() - timedelta(hours=1))
        self.assertTrue(Notifikasi.objects.get().lewat_tenggat)
        self.client.force_login(self.hewan)
        r = self.client.get(reverse("koordinasi"))
        self.assertContains(r, "Lewat tenggat")
        self.assertEqual(r.context["ringkas"]["lewat"], 1)
        r2 = self.client.get(reverse("koordinasi"), {"status": "lewat"})
        self.assertContains(r2, "ILI naik dua minggu")

    def test_ditanggapi_tidak_dianggap_lewat_tenggat(self):
        self.kirim()
        n = Notifikasi.objects.get()
        self.client.force_login(self.hewan)
        self.client.post(reverse("notifikasi_tanggapi", args=[n.pk]), {"aksi": "ditanggapi", "tanggapan": "Sudah dicek"})
        Notifikasi.objects.update(tenggat=timezone.now() - timedelta(hours=1))
        self.assertFalse(Notifikasi.objects.get().lewat_tenggat)

    def test_selesai_oleh_pengirim_penerima_atau_analis_saja(self):
        self.kirim()
        n = Notifikasi.objects.get()
        url = reverse("notifikasi_tanggapi", args=[n.pk])
        self.client.force_login(self.luar)
        self.assertEqual(self.client.post(url, {"aksi": "selesai"}).status_code, 403)
        self.client.force_login(self.manusia)       # pengirim
        self.client.post(url, {"aksi": "selesai"})
        n.refresh_from_db()
        self.assertEqual(n.status, "selesai")

    def test_halaman_awal_setelah_masuk(self):
        self.client.force_login(self.hewan)
        self.assertRedirects(self.client.get(reverse("setelah_masuk")), reverse("koordinasi"), fetch_redirect_response=False)
        self.client.force_login(self.analis)
        self.assertRedirects(self.client.get(reverse("setelah_masuk")), reverse("beranda"), fetch_redirect_response=False)

    def test_notifikasi_otomatis_memiliki_tenggat(self):
        from .models import SelSkor
        from .koordinasi import notifikasi_otomatis
        for m in range(36, 41):
            SelSkor.objects.create(mode="publik", wilayah=self.a, tahun=2026, minggu=m, skor=3, manusia_aktif=True)
            Sinyal.objects.create(mode="publik", wilayah=self.a, tahun=2026, minggu=m)
        self.assertGreater(notifikasi_otomatis("publik"), 0)
        self.assertFalse(Notifikasi.objects.filter(otomatis=True, tenggat__isnull=True).exists())
