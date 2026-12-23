"""Tarik kembali unggahan yang sudah diimpor: hapus baris baru, pulihkan baris yang ditimpa, hitung ulang, hanya Analis."""
from datetime import date

from django.contrib.auth.models import Group, User
from django.test import TestCase

from .models import AuditLog, DataLingkungan, Unggahan, Wilayah
from .peran import ADMIN_ANALIS, INPUT_DATA
from .sumber import pastikan_sumber
from .validasi import buat_unggahan, impor_unggahan, ringkasan_tarik, tarik_kembali

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
HARI = date(2026, 10, 15)


def csv(*baris):
    return ("kode_wilayah,tahun,minggu,curah_hujan_mm\n" + "".join(f"{k},2026,{m},{v}\n" for k, m, v in baris)).encode()


class TarikKembaliTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Uji", geojson=GEO)
        for g in (ADMIN_ANALIS, INPUT_DATA):
            Group.objects.get_or_create(name=g)
        cls.analis = User.objects.create_user("an", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))
        cls.petugas = User.objects.create_user("pe", password="x-Uji-12345")
        cls.petugas.groups.add(Group.objects.get(name=INPUT_DATA))

    def _impor(self, isi, nama="x.csv"):
        u = buat_unggahan("chirps", nama, isi, hari_ini=HARI)
        impor_unggahan(u)
        u.refresh_from_db()
        return u

    def test_baris_baru_dihapus_dan_yang_ditimpa_dipulihkan(self):
        u1 = self._impor(csv(("3201", 30, 10)), "a.csv")
        u2 = self._impor(csv(("3201", 30, 99), ("3201", 31, 5)), "b.csv")      # minggu 30 ditimpa, minggu 31 baru
        self.assertEqual(ringkasan_tarik(u2), {"dihapus": 1, "dipulihkan": 1, "tanpa_jejak": False})
        hasil = tarik_kembali(u2)
        self.assertEqual((hasil["dihapus"], hasil["dipulihkan"]), (1, 1))
        d = DataLingkungan.objects.get()
        self.assertEqual((d.minggu, d.curah_hujan_mm, d.unggahan_id), (30, 10, u1.pk))   # nilai dan pemilik lama kembali
        u2.refresh_from_db()
        self.assertEqual(u2.status, "ditarik")
        with self.assertRaises(ValueError):
            tarik_kembali(u2)                                                # tidak bisa dua kali

    def test_baris_yang_kemudian_ditimpa_unggahan_lain_tidak_disentuh(self):
        u1 = self._impor(csv(("3201", 30, 10)), "a.csv")
        self._impor(csv(("3201", 30, 77)), "b.csv")                          # u2 menimpa baris milik u1
        hasil = tarik_kembali(u1)
        self.assertEqual(hasil["dihapus"], 0)
        self.assertEqual(DataLingkungan.objects.get().curah_hujan_mm, 77)

    def test_unggahan_lama_tanpa_jejak_menghapus_barisnya(self):
        u = self._impor(csv(("3201", 30, 10)), "a.csv")
        Unggahan.objects.filter(pk=u.pk).update(jejak_impor=None)
        u.refresh_from_db()
        self.assertTrue(ringkasan_tarik(u)["tanpa_jejak"])
        tarik_kembali(u)
        self.assertEqual(DataLingkungan.objects.count(), 0)

    def test_hanya_admin_analis_lewat_tampilan_dan_tercatat_audit(self):
        u = self._impor(csv(("3201", 30, 10)))
        self.client.force_login(self.petugas)
        self.assertEqual(self.client.post(f"/unggah/{u.pk}/tarik/").status_code, 403)
        self.assertEqual(DataLingkungan.objects.count(), 1)
        self.client.force_login(self.analis)
        r = self.client.post(f"/unggah/{u.pk}/tarik/", follow=True)
        self.assertContains(r, "ditarik kembali")
        self.assertEqual(DataLingkungan.objects.count(), 0)
        self.assertTrue(AuditLog.objects.filter(aksi="unggah_tarik").exists())

    def test_tombol_hanya_untuk_admin_analis(self):
        u = self._impor(csv(("3201", 30, 10)))
        self.client.force_login(self.petugas)
        self.assertNotContains(self.client.get(f"/unggah/{u.pk}/"), "Tarik kembali unggahan")
        self.client.force_login(self.analis)
        self.assertContains(self.client.get(f"/unggah/{u.pk}/"), "Tarik kembali unggahan")
