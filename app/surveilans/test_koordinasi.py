"""Uji koordinasi lintas sektor tingkat kab/kota."""
from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog, Notifikasi, ProfilKoordinasi, Sinyal, Wilayah
from .peran import ADMIN_ANALIS

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class KoordinasiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        cls.b = Wilayah.objects.create(kode="3271", nama="Kota B", jenis="Kota", provinsi="Uji", geojson=GEO)
        cls.sa = Sinyal.objects.create(mode="sintetis", wilayah=cls.a, tahun=2026, minggu=40)
        cls.sb = Sinyal.objects.create(mode="sintetis", wilayah=cls.b, tahun=2026, minggu=40)
        cls.analis = User.objects.create_user("an", password="x")
        cls.analis.groups.add(Group.objects.create(name=ADMIN_ANALIS))
        cls.manusia = User.objects.create_user("m", password="x")
        ProfilKoordinasi.objects.create(pengguna=cls.manusia, domain="manusia").wilayah.add(cls.a)
        cls.hewan_a = User.objects.create_user("ha", password="x")
        ProfilKoordinasi.objects.create(pengguna=cls.hewan_a, domain="hewan").wilayah.add(cls.a)
        cls.hewan_b = User.objects.create_user("hb", password="x")
        ProfilKoordinasi.objects.create(pengguna=cls.hewan_b, domain="hewan").wilayah.add(cls.b)
        cls.tanpa = User.objects.create_user("t", password="x")

    def kirim(self, user, sinyal, **data):
        self.client.force_login(user)
        d = {"ke": ["hewan"], "pesan": "Lonjakan ILI, mohon cek unggas"}
        d.update(data)
        return self.client.post(reverse("notifikasi_kirim", args=[sinyal.pk]), d)

    def test_kirim_dan_terima_di_kabkota_yang_sama(self):
        self.kirim(self.manusia, self.sa)
        n = Notifikasi.objects.get()
        self.assertEqual((n.dari_domain, n.ke_domain, n.wilayah_id), ("manusia", "hewan", "3201"))
        self.assertTrue(AuditLog.objects.filter(aksi="kirim_notifikasi").exists())
        self.client.force_login(self.hewan_a)
        self.assertContains(self.client.get(reverse("koordinasi")), "Lonjakan ILI")

    def test_penerima_kabkota_lain_tidak_melihat(self):
        self.kirim(self.manusia, self.sa)
        self.client.force_login(self.hewan_b)
        self.assertNotContains(self.client.get(reverse("koordinasi")), "Lonjakan ILI")
        r = self.client.post(reverse("notifikasi_tanggapi", args=[Notifikasi.objects.get().pk]),
                             {"aksi": "dibaca"})
        self.assertEqual(r.status_code, 403)

    def test_pengirim_di_luar_cakupan_ditolak(self):
        self.assertEqual(self.kirim(self.manusia, self.sb).status_code, 403)
        self.assertEqual(Notifikasi.objects.count(), 0)

    def test_tanpa_profil_ditolak(self):
        self.assertEqual(self.kirim(self.tanpa, self.sa).status_code, 403)
        self.client.force_login(self.tanpa)
        self.assertEqual(self.client.get(reverse("koordinasi")).status_code, 403)

    def test_tidak_bisa_kirim_ke_domain_sendiri_dan_tidak_menggandakan(self):
        self.kirim(self.manusia, self.sa, ke=["manusia"])
        self.assertEqual(Notifikasi.objects.count(), 0)
        self.kirim(self.manusia, self.sa)
        self.kirim(self.manusia, self.sa)
        self.assertEqual(Notifikasi.objects.count(), 1)

    def test_analis_pilih_domain_asal_dan_tanggapan(self):
        self.kirim(self.analis, self.sa, dari="lingkungan", ke=["manusia", "hewan"])
        self.assertEqual(Notifikasi.objects.count(), 2)
        self.client.force_login(self.hewan_a)
        n = Notifikasi.objects.get(ke_domain="hewan")
        self.client.post(reverse("notifikasi_tanggapi", args=[n.pk]), {"aksi": "ditanggapi", "tanggapan": "Sampel diambil"})
        n.refresh_from_db()
        self.assertEqual((n.status, n.ditanggapi_oleh), ("ditanggapi", self.hewan_a))


class NotifikasiOtomatisTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        from .models import SelSkor
        cls.w = Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        for m in range(36, 41):
            SelSkor.objects.create(mode="publik", wilayah=cls.w, tahun=2026, minggu=m, skor=3, manusia_aktif=True)
            Sinyal.objects.create(mode="publik", wilayah=cls.w, tahun=2026, minggu=m)

    def test_hanya_domain_belum_aktif_dan_minggu_stabil(self):
        from .koordinasi import notifikasi_otomatis
        self.assertEqual(notifikasi_otomatis("publik"), 6)   # W36-38 (W39-40 sementara) x {hewan, lingkungan}
        self.assertEqual(set(Notifikasi.objects.values_list("ke_domain", flat=True)), {"hewan", "lingkungan"})
        self.assertFalse(Notifikasi.objects.filter(sinyal__minggu__in=[39, 40]).exists())
        n = Notifikasi.objects.first()
        self.assertTrue(n.otomatis)
        self.assertEqual(n.asal, "Sistem (otomatis)")

    def test_idempoten_dan_tidak_kirim_ulang_setelah_dibaca(self):
        from .koordinasi import notifikasi_otomatis
        notifikasi_otomatis("publik")
        Notifikasi.objects.update(status="dibaca")
        self.assertEqual(notifikasi_otomatis("publik"), 0)
        self.assertEqual(Notifikasi.objects.count(), 6)

    def test_sinyal_diabaikan_dilewati(self):
        from .koordinasi import notifikasi_otomatis
        Sinyal.objects.filter(minggu=37).update(status="diabaikan")
        self.assertEqual(notifikasi_otomatis("publik"), 4)

    def test_dipanggil_saat_hitung_ulang(self):
        from unittest import mock
        from . import triangulasi
        with mock.patch.object(triangulasi, "mode_tersedia", return_value=["publik"]), \
                mock.patch.object(triangulasi, "hitung_mode", return_value=0), \
                mock.patch("surveilans.koordinasi.notifikasi_otomatis") as m:
            triangulasi.hitung_ulang_semua()
        m.assert_called_once_with("publik")
