"""Hak akses terperinci: izin halus per tindakan, cakupan hierarkis provinsi -> kab/kota, dan halaman ikhtisar akses."""
from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase

from . import koordinasi as KO
from .models import ProfilKoordinasi, Wilayah
from .peran import ADMIN_ANALIS, INPUT_DATA, IZIN, VIEWER, izin_efektif, punya_izin

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


def pengguna(nama, grup=None, super_=False):
    u = User.objects.create_user(nama, password="x-Uji-12345", is_superuser=super_, is_staff=super_)
    if grup:
        u.groups.add(Group.objects.get_or_create(name=grup)[0])
    return u


class IzinTest(TestCase):
    def test_paket_bawaan_per_peran(self):
        analis, petugas, pembaca, admin = (pengguna("a", ADMIN_ANALIS), pengguna("p", INPUT_DATA), pengguna("v", VIEWER),
                                           pengguna("s", super_=True))
        self.assertTrue(punya_izin(analis, "lihat_audit") and punya_izin(analis, "tarik_kembali_unggahan"))
        self.assertFalse(punya_izin(analis, "kelola_akses"))
        self.assertEqual(izin_efektif(petugas), {"unggah", "impor"})
        self.assertEqual(izin_efektif(pembaca), set())
        self.assertEqual(izin_efektif(admin), set(IZIN))

    def test_izin_per_pengguna_tanpa_mengubah_peran(self):
        v = pengguna("v2", VIEWER)
        self.assertFalse(punya_izin(v, "lihat_audit"))
        v.user_permissions.add(Permission.objects.get(codename="izin_lihat_audit"))
        v = User.objects.get(pk=v.pk)                           # buang cache izin
        self.assertTrue(punya_izin(v, "lihat_audit"))
        self.assertFalse(punya_izin(v, "tarik_kembali_unggahan"))
        self.client.force_login(v)
        self.assertEqual(self.client.get("/audit/").status_code, 200)

    def test_izin_lewat_grup_baru(self):
        g = Group.objects.create(name="Verifikator")
        g.permissions.add(Permission.objects.get(codename="izin_ubah_status_sinyal"))
        u = pengguna("v3", VIEWER)
        u.groups.add(g)
        self.assertEqual(izin_efektif(User.objects.get(pk=u.pk)), {"ubah_status_sinyal"})

    def test_tindakan_sensitif_ditolak_tanpa_izin(self):
        self.client.force_login(pengguna("p2", INPUT_DATA))
        self.assertEqual(self.client.get("/audit/").status_code, 403)
        self.assertEqual(self.client.post("/unggah/1/tarik/").status_code, 403)
        self.assertEqual(self.client.post("/sumber-publik/tarik/", {"konektor": "semua"}).status_code, 403)
        self.assertEqual(self.client.get("/unggah/").status_code, 200)


class CakupanHierarkisTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for kode, nama, prov in (("3201", "Kab. Bogor", "Jawa Barat"), ("3273", "Kota Bandung", "Jawa Barat"), ("3374", "Kota Semarang", "Jawa Tengah")):
            Wilayah.objects.create(kode=kode, nama=nama, jenis="Kabupaten", provinsi=prov, geojson=GEO)

    def _profil(self, nama, **kw):
        p = ProfilKoordinasi.objects.create(pengguna=pengguna(nama, VIEWER), domain="manusia", **kw)
        return p

    def test_provinsi_mewarisi_semua_kab_kota(self):
        p = self._profil("kp", provinsi_kode="32")
        self.assertEqual(KO._cakupan(p), {"3201", "3273"})
        self.assertTrue(KO.bisa_kirim(p.pengguna, "3201"))
        self.assertFalse(KO.bisa_kirim(p.pengguna, "3374"))

    def test_gabungan_provinsi_dan_daftar_eksplisit(self):
        p = self._profil("kp2", provinsi_kode="32")
        p.wilayah.add(Wilayah.objects.get(kode="3374"))
        self.assertEqual(KO._cakupan(p), {"3201", "3273", "3374"})

    def test_beberapa_provinsi(self):
        p = self._profil("kp3", provinsi_kode="32, 33")
        self.assertEqual(KO._cakupan(p), {"3201", "3273", "3374"})

    def test_provinsi_tak_cocok_tidak_membuka_semua_wilayah(self):
        p = self._profil("kp4", provinsi_kode="99")
        self.assertEqual(KO._cakupan(p), {"-"})
        self.assertFalse(KO.bisa_kirim(p.pengguna, "3201"))

    def test_tanpa_penugasan_tetap_semua_wilayah(self):
        self.assertEqual(KO._cakupan(self._profil("kp5")), set())


class HalamanAksesTest(TestCase):
    def test_hanya_pemegang_izin_kelola_akses(self):
        pengguna("dinkes_x", VIEWER)
        self.client.force_login(pengguna("an", ADMIN_ANALIS))
        self.assertEqual(self.client.get("/akses/").status_code, 403)
        self.client.force_login(pengguna("root", super_=True))
        r = self.client.get("/akses/")
        self.assertContains(r, "Hak akses")
        self.assertContains(r, "dinkes_x")
        self.assertContains(r, "tarik_kembali_unggahan")
        self.assertContains(r, "Admin (superuser)")
