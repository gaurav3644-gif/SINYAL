"""Hierarki daerah (nasional > provinsi > kab/kota) di Tinjauan, Daftar semua minggu, koordinasi, serta pemakaian anonim dan menu."""
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.test import TestCase

from . import koordinasi as KO
from .models import Notifikasi, PemakaianHalaman, ProfilKoordinasi, SelSkor, Sinyal, Wilayah
from .peran import ADMIN_ANALIS, VIEWER

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
KODE = (("3201", "Kab. Bogor", "Jawa Barat"), ("3273", "Kota Bandung", "Jawa Barat"), ("3471", "Kota Yogyakarta", "DI Yogyakarta"))


class HierarkiTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for g in (ADMIN_ANALIS, VIEWER):
            Group.objects.get_or_create(name=g)
        cls.w = {}
        for k, n, p in KODE:
            cls.w[k] = Wilayah.objects.create(kode=k, nama=n, jenis="Kota", provinsi=p, geojson=GEO)
            SelSkor.objects.create(mode="publik", wilayah=cls.w[k], tahun=2026, minggu=40, manusia_aktif=True, lingkungan_aktif=True,
                                   ada_data_manusia=True, ada_data_lingkungan=True, skor=2,
                                   alasan={"manusia": ["Sentinel SARI 16 naik 2.0x dari minggu sebelumnya [M3]"], "hewan": [], "lingkungan": []})
            Sinyal.objects.create(mode="publik", wilayah=cls.w[k], tahun=2026, minggu=40)
        cls.analis = User.objects.create_user("an", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))

    def _koord(self, nama, **kw):
        u = User.objects.create_user(nama, password="x-Uji-12345")
        u.groups.add(Group.objects.get(name=VIEWER))
        p = ProfilKoordinasi.objects.create(pengguna=u, domain="manusia", provinsi_kode=kw.pop("provinsi_kode", ""))
        for k in kw.get("wilayah", []):
            p.wilayah.add(self.w[k])
        return u

    def _kode_tinjauan(self, user, query=""):
        self.client.force_login(user)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40" + query)
        return r, {b["kode"] for b in r.context["baris"]}

    def test_tingkat_cakupan(self):
        self.assertEqual(KO.tingkat_cakupan(self.analis), "nasional")
        self.assertEqual(KO.tingkat_cakupan(self._koord("prov", provinsi_kode="32")), "provinsi")
        self.assertEqual(KO.tingkat_cakupan(self._koord("kab", wilayah=["3471"])), "kabkota")
        self.assertEqual(KO.tingkat_cakupan(self._koord("nas")), "nasional")

    def test_analis_melihat_semua_dan_bisa_pilih_provinsi(self):
        _, kode = self._kode_tinjauan(self.analis)
        self.assertEqual(kode, {"3201", "3273", "3471"})
        _, kode = self._kode_tinjauan(self.analis, "&lingkup=prov:34")
        self.assertEqual(kode, {"3471"})

    def test_pengguna_provinsi_hanya_melihat_provinsinya_secara_bawaan(self):
        u = self._koord("jabar", provinsi_kode="32")
        r, kode = self._kode_tinjauan(u)
        self.assertEqual(kode, {"3201", "3273"})
        self.assertContains(r, "Cakupan saya (2 kab/kota)")

    def test_pengguna_kabkota_hanya_melihat_wilayahnya(self):
        u = self._koord("yogya", wilayah=["3471"])
        _, kode = self._kode_tinjauan(u)
        self.assertEqual(kode, {"3471"})

    def test_lingkup_di_luar_cakupan_tidak_membocorkan_wilayah_lain_pada_pilihan_provinsi(self):
        u = self._koord("jabar2", provinsi_kode="32")
        _, kode = self._kode_tinjauan(u, "&lingkup=prov:34")        # provinsi lain ditolak: kembali ke cakupan sendiri
        self.assertEqual(kode, {"3201", "3273"})
        r, kode = self._kode_tinjauan(u, "&lingkup=ngawur")         # nilai tidak dikenal kembali ke cakupan sendiri
        self.assertEqual(kode, {"3201", "3273"})

    def test_csv_mengikuti_lingkup(self):
        self.client.force_login(self._koord("yogya2", wilayah=["3471"]))
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40&format=csv")
        teks = r.content.decode("utf-8")
        self.assertIn("3471", teks)
        self.assertNotIn("3273", teks)

    def test_daftar_semua_minggu_mengikuti_cakupan(self):
        self.client.force_login(self._koord("jabar3", provinsi_kode="32"))
        r = self.client.get("/sinyal/")
        self.assertContains(r, "Kota Bandung")
        self.assertNotContains(r, "Kota Yogyakarta<")
        self.assertContains(r, "Semua minggu")

    def test_notifikasi_masuk_provinsi_mencakup_kabkota_di_dalamnya(self):
        u = self._koord("jabar4", provinsi_kode="32")
        for k in ("3201", "3471"):
            Notifikasi.objects.create(sinyal=Sinyal.objects.get(wilayah_id=k), wilayah_id=k, ke_domain="manusia", pesan="x", otomatis=True)
        self.assertEqual(set(KO.qs_masuk(u).values_list("wilayah_id", flat=True)), {"3201"})

    def test_akun_demo_provinsi_menyimpan_kode_provinsi_dan_mewarisi_kabkota_baru(self):
        call_command("buat_akun_domain", verbosity=0)
        p = ProfilKoordinasi.objects.get(pengguna__username="dinkes_prov_diy")
        self.assertEqual(p.provinsi_kode, "34")
        self.assertEqual(KO._cakupan(p), {"3471"})
        Wilayah.objects.create(kode="3404", nama="Kab. Sleman", jenis="Kabupaten", provinsi="DI Yogyakarta", geojson=GEO)
        self.assertEqual(KO._cakupan(p), {"3471", "3404"})        # tanpa daftar ulang
        self.assertEqual(KO.tingkat_cakupan(p.pengguna), "provinsi" if len(KO._cakupan(p)) > 1 else "kabkota")


class MenuDanPemakaianTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.u = User.objects.create_user("an2", password="x-Uji-12345")
        cls.u.groups.add(Group.objects.get_or_create(name=ADMIN_ANALIS)[0])

    def test_menu_baru_tanpa_daftar_temuan_terpisah_dan_tab_ada(self):
        self.client.force_login(self.u)
        r = self.client.get("/tinjauan/")
        self.assertNotContains(r, "<b>Daftar temuan</b>")
        self.assertContains(r, "Tinjauan temuan")
        self.assertContains(r, 'class="menu-langsung')
        for url, teks in (("/sinyal/", "Per minggu"), ("/kelengkapan/", "Sumber data publik"), ("/sumber-publik/", "Kelengkapan pelaporan")):
            self.assertContains(self.client.get(url), teks)

    def test_pemakaian_dicatat_anonim_dan_tampil_di_kinerja(self):
        self.client.force_login(self.u)
        self.client.get("/prakiraan/")
        self.client.get("/prakiraan/")
        self.client.get("/tinjauan/?format=csv")                                 # unduhan tidak dihitung
        self.assertEqual(PemakaianHalaman.objects.get(halaman="prakiraan").jumlah, 2)
        self.assertFalse(PemakaianHalaman.objects.filter(halaman="tinjauan").exists())
        self.assertFalse(hasattr(PemakaianHalaman, "pengguna"))                  # anonim: tidak menyimpan pengguna
        r = self.client.get("/kinerja/")
        self.assertContains(r, "Pemakaian halaman")
        self.assertContains(r, "Prakiraan")


class KosakataTest(TestCase):
    """Istilah yang sudah dipensiunkan tidak boleh muncul lagi di halaman: satu konsep, satu nama."""
    DILARANG = ("Daftar temuan", "Tinjauan mingguan", "Daftar sinyal", "Kelengkapan data", "Kinerja sistem")

    def test_halaman_utama_memakai_kosakata_seragam(self):
        u = User.objects.create_user("kv", password="x-Uji-12345", is_superuser=True)
        self.client.force_login(u)
        for url in ("/", "/beranda/", "/tinjauan/", "/sinyal/", "/kelengkapan/", "/sumber-publik/", "/tentang/", "/kinerja/", "/ekspor/",
                    "/koordinasi/", "/prakiraan/", "/akses/"):
            r = self.client.get(url, follow=True)
            for kata in self.DILARANG:
                self.assertNotContains(r, kata, msg_prefix=f"{url}: ")


class PesanBaruTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for k, n, p in KODE:
            Wilayah.objects.create(kode=k, nama=n, jenis="Kota", provinsi=p, geojson=GEO)
        cls.analis = User.objects.create_user("an3", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get_or_create(name=ADMIN_ANALIS)[0])

    def _koord(self, nama, domain="manusia", **kw):
        u = User.objects.create_user(nama, password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        p = ProfilKoordinasi.objects.create(pengguna=u, domain=domain, provinsi_kode=kw.get("provinsi_kode", ""))
        for k in kw.get("wilayah", []):
            p.wilayah.add(Wilayah.objects.get(kode=k))
        return u

    def _kirim(self, user, **kw):
        self.client.force_login(user)
        d = {"wilayah": "3471", "ke": ["hewan", "lingkungan"], "terlihat": "Ada unggas mati", "diminta": "Cek laporan hewan", "tenggat_jam": "24"}
        d.update(kw)
        return self.client.post("/koordinasi/baru/", d)

    def test_koordinator_kirim_tanpa_sinyal_asal_dari_profil(self):
        u = self._koord("dinkes_y", wilayah=["3471"])
        self._kirim(u)
        n = Notifikasi.objects.filter(sinyal__isnull=True)
        self.assertEqual({(x.dari_domain, x.ke_domain) for x in n}, {("manusia", "hewan"), ("manusia", "lingkungan")})
        self.assertTrue(all(x.tenggat and x.dibuat_oleh == u and not x.otomatis for x in n))

    def test_penerima_melihat_dan_halaman_menampilkan_pesan_manual(self):
        self._kirim(self._koord("dinkes_y2", wilayah=["3471"]))
        pen = self._koord("hewan_y", domain="hewan", wilayah=["3471"])
        self.client.force_login(pen)
        r = self.client.get("/koordinasi/")
        self.assertContains(r, "pesan manual")
        self.assertContains(r, "Ada unggas mati")

    def test_di_luar_cakupan_ditolak(self):
        r = self._kirim(self._koord("dinkes_b", wilayah=["3201"]))     # kab/kota Yogya di luar cakupan Bogor
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Notifikasi.objects.exists())

    def test_pengguna_provinsi_boleh_kabkota_dalam_provinsinya(self):
        r = self._kirim(self._koord("prov_diy", provinsi_kode="34"))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Notifikasi.objects.count(), 2)

    def test_analis_wajib_memilih_sektor_asal_dan_tidak_boleh_ke_sektor_sendiri(self):
        self._kirim(self.analis)
        self.assertEqual(Notifikasi.objects.count(), 0)
        self._kirim(self.analis, dari="hewan", ke=["hewan", "manusia"])
        self.assertEqual([(x.dari_domain, x.ke_domain) for x in Notifikasi.objects.all()], [("hewan", "manusia")])

    def test_isi_wajib_dan_duplikat_tidak_digandakan(self):
        u = self._koord("dinkes_y3", wilayah=["3471"])
        self._kirim(u, diminta="")
        self.assertEqual(Notifikasi.objects.count(), 0)
        self._kirim(u)
        self._kirim(u)
        self.assertEqual(Notifikasi.objects.count(), 2)

    def test_pembaca_tanpa_penugasan_ditolak(self):
        u = User.objects.create_user("polos", password="x-Uji-12345")
        self.assertEqual(self._kirim(u).status_code, 403)

    def test_pesan_manual_lewat_tenggat_muncul_di_tinjauan_tanpa_galat(self):
        from datetime import timedelta

        from django.utils import timezone
        Notifikasi.objects.create(sinyal=None, wilayah_id="3471", dari_domain="manusia", ke_domain="hewan", pesan="x",
                                  tenggat=timezone.now() - timedelta(hours=1))
        SelSkor.objects.create(mode="publik", wilayah_id="3471", tahun=2026, minggu=40, manusia_aktif=True, lingkungan_aktif=True,
                               ada_data_manusia=True, ada_data_lingkungan=True, skor=2, alasan={"manusia": [], "hewan": [], "lingkungan": []})
        self.client.force_login(self.analis)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40")
        self.assertContains(r, "pesan manual")


class FormTindakDalamBarisTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for g in (ADMIN_ANALIS, VIEWER):
            Group.objects.get_or_create(name=g)
        cls.w = Wilayah.objects.create(kode="3471", nama="Kota Yogyakarta", jenis="Kota", provinsi="DI Yogyakarta", geojson=GEO)
        SelSkor.objects.create(mode="publik", wilayah=cls.w, tahun=2026, minggu=40, manusia_aktif=True, lingkungan_aktif=True,
                               ada_data_manusia=True, ada_data_lingkungan=True, skor=2,
                               alasan={"manusia": ["Sentinel SARI 16 naik 2.0x dari minggu sebelumnya [M3]"], "hewan": [], "lingkungan": []})
        cls.sy = Sinyal.objects.create(mode="publik", wilayah=cls.w, tahun=2026, minggu=40)
        cls.analis = User.objects.create_user("an_f", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))
        cls.pembaca = User.objects.create_user("pb_f", password="x-Uji-12345")
        cls.pembaca.groups.add(Group.objects.get(name=VIEWER))

    def _kirim(self, **kw):
        d = {"status": "diteruskan", "hasil_verifikasi": "benar", "upaya": "Penyelidikan epidemiologi selesai", "rencana_tindak_lanjut": "Pantau 2 minggu",
             "catatan": "ok", "kembali": "/tinjauan/?tahun=2026&minggu=40&lingkup=semua"}
        d.update(kw)
        return self.client.post(f"/sinyal/{self.sy.pk}/status/", d)

    def test_form_tampil_untuk_analis_dan_tidak_untuk_pembaca(self):
        self.client.force_login(self.analis)
        self.assertContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Simpan tindak lanjut")
        self.client.force_login(self.pembaca)
        self.assertNotContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Simpan tindak lanjut")

    def test_simpan_dari_baris_kembali_ke_baris_itu_dan_mengisi_verifikasi(self):
        self.client.force_login(self.analis)
        r = self._kirim()
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].endswith("#t-3471") and r["Location"].startswith("/tinjauan/"))
        self.sy.refresh_from_db()
        self.assertEqual((self.sy.status, self.sy.hasil_verifikasi, self.sy.upaya), ("diteruskan", "benar", "Penyelidikan epidemiologi selesai"))
        self.assertIsNotNone(self.sy.waktu_verifikasi)
        self.assertContains(self.client.get(r["Location"].split("#")[0]), "disimpan")

    def test_pembaca_ditolak_dan_pengalihan_luar_diabaikan(self):
        self.client.force_login(self.pembaca)
        self.assertEqual(self._kirim().status_code, 403)
        self.client.force_login(self.analis)
        r = self._kirim(kembali="//jahat.example/x")
        self.assertEqual(r.status_code, 200)                                # tidak dialihkan ke luar; memakai respons baris lama


class FormNotifikasiDalamBarisTest(FormTindakDalamBarisTest):
    """Mewarisi fixture; menguji pengiriman notifikasi dari baris Tinjauan."""

    def _notif(self, **kw):
        d = {"dari": "manusia", "ke": ["hewan"], "terlihat": "Kasus naik", "diminta": "Periksa unggas", "tenggat_jam": "24",
             "next": "/tinjauan/?tahun=2026&minggu=40&lingkup=semua#t-3471"}
        d.update(kw)
        return self.client.post(f"/sinyal/{self.sy.pk}/notifikasi/", d)

    def test_form_notifikasi_tampil_untuk_analis_dan_koordinator_bukan_pembaca_polos(self):
        self.client.force_login(self.analis)
        self.assertContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Kirim notifikasi ke sektor lain")
        self.client.force_login(self.pembaca)
        self.assertNotContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Kirim notifikasi ke sektor lain")
        koord = User.objects.create_user("kd_f", password="x-Uji-12345")
        koord.groups.add(Group.objects.get(name=VIEWER))
        ProfilKoordinasi.objects.create(pengguna=koord, domain="manusia").wilayah.add(self.w)
        self.client.force_login(koord)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40")
        self.assertContains(r, "Kirim notifikasi ke sektor lain")
        self.assertNotContains(r, "Dari sektor")        # koordinator mengirim atas nama sektornya sendiri

    def test_kirim_dari_baris_kembali_ke_baris_itu(self):
        self.client.force_login(self.analis)
        r = self._notif()
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].endswith("#t-3471"))
        n = Notifikasi.objects.get()
        self.assertEqual((n.dari_domain, n.ke_domain, n.sinyal_id), ("manusia", "hewan", self.sy.pk))

    def test_koordinator_di_luar_cakupan_tidak_melihat_formnya(self):
        koord = User.objects.create_user("kd_lain", password="x-Uji-12345")
        koord.groups.add(Group.objects.get(name=VIEWER))
        Wilayah.objects.create(kode="3201", nama="Kab. Bogor", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        ProfilKoordinasi.objects.create(pengguna=koord, domain="manusia").wilayah.add(Wilayah.objects.get(kode="3201"))
        self.client.force_login(koord)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40&lingkup=semua")
        self.assertNotContains(r, "Kirim notifikasi ke sektor lain")
        self.assertEqual(self._notif().status_code, 403)
