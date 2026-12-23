"""Evaluasi surveilans menurut model logika, status izin data per sumber."""
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import TestCase
from django.utils import timezone

from . import kinerja as KJ
from .models import Notifikasi, ProfilKoordinasi, Sinyal, SumberData, Wilayah
from .peran import VIEWER
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class KinerjaTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        cls.w = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        cls.user = User.objects.create_user("kj", password="x-Uji-12345")
        cls.user.groups.add(Group.objects.get_or_create(name=VIEWER)[0])

    def test_lima_tahap_berurutan_dan_semua_indikator_punya_status(self):
        k = KJ.kinerja()
        self.assertEqual([t["kode"] for t in k["tahap"]], ["masukan", "aktivitas", "keluaran", "hasil", "dampak"])
        for t in k["tahap"]:
            self.assertTrue(t["indikator"], t["kode"])
            for i in t["indikator"]:
                self.assertIn(i["status"], (KJ.TERUKUR, KJ.SEBAGIAN, KJ.BELUM))
            self.assertEqual(t["n_total"], len(t["indikator"]))

    def test_dampak_tidak_pernah_diisi_angka_palsu(self):
        k = KJ.kinerja()
        dampak = next(t for t in k["tahap"] if t["kode"] == "dampak")
        self.assertEqual(dampak["n_terukur"], 0)
        beban = dampak["indikator"][0]
        self.assertEqual((beban["status"], beban["nilai"]), (KJ.BELUM, "belum dapat disimpulkan"))

    def test_respons_koordinasi_dihitung_dari_notifikasi(self):
        s = Sinyal.objects.create(mode="publik", wilayah=self.w, tahun=2026, minggu=40)
        sekarang = timezone.now()
        a = Notifikasi.objects.create(sinyal=s, wilayah=self.w, ke_domain="hewan", pesan="x", status="selesai",
                                      waktu_tanggapan=sekarang + timedelta(hours=10))
        Notifikasi.objects.create(sinyal=s, wilayah=self.w, ke_domain="lingkungan", pesan="y", status="baru",
                                  tenggat=sekarang - timedelta(hours=1))
        hasil = {i["nama"]: i for t in KJ.kinerja(sekarang)["tahap"] if t["kode"] == "hasil" for i in t["indikator"]}
        self.assertIn("50%", hasil["Notifikasi ditanggapi (90 hari)"]["nilai"])
        self.assertEqual(hasil["Notifikasi lewat tenggat belum ditanggapi"]["nilai"], "1")
        self.assertEqual(hasil["Waktu tanggapan (median, jam)"]["nilai"], "10")
        self.assertIsNotNone(a.pk)

    def test_penanggung_jawab_per_sektor_dihitung_dari_cakupan(self):
        p = ProfilKoordinasi.objects.create(pengguna=self.user, domain="manusia")
        p.wilayah.add(self.w)
        masukan = next(t for t in KJ.kinerja()["tahap"] if t["kode"] == "masukan")
        pj = next(i for i in masukan["indikator"] if i["nama"].startswith("Kab/kota dengan penanggung jawab"))
        self.assertIn("Manusia: 1 kab/kota", pj["nilai"])

    def test_halaman_dapat_dibuka_semua_pengguna_masuk(self):
        self.client.force_login(self.user)
        r = self.client.get("/kinerja/")
        for judul in ("Masukan", "Aktivitas", "Keluaran", "Hasil", "Dampak", "Pertanyaan keputusan", "Saran narasumber"):
            self.assertContains(r, judul)
        self.assertContains(r, "belum dapat disimpulkan")
        self.client.logout()
        self.assertEqual(self.client.get("/kinerja/").status_code, 302)

    def test_saran_narasumber_punya_status_yang_sah(self):
        for saran, status, ket in KJ.SARAN:
            self.assertIn(status, ("sudah", "sebagian", "rencana", "belum"), saran)
            self.assertTrue(ket.strip())


class StatusIzinTest(TestCase):
    def test_status_awal_sumber_terbuka_dan_belum_jelas(self):
        pastikan_sumber()
        self.assertEqual(SumberData.objects.get(pk="worldpop_ppp").status_izin, "lisensi_terbuka")
        self.assertEqual(SumberData.objects.get(pk="sentinel_pkm").status_izin, "belum_jelas")
        self.assertEqual(SumberData.objects.get(pk="dhis2_manusia").status_izin, "perjanjian_diperlukan")

    def test_status_yang_sudah_dikonfirmasi_tidak_ditimpa(self):
        pastikan_sumber()
        SumberData.objects.filter(pk="sentinel_pkm").update(status_izin="izin_tertulis", catatan_izin="surat 12/2026")
        pastikan_sumber()
        s = SumberData.objects.get(pk="sentinel_pkm")
        self.assertEqual((s.status_izin, s.catatan_izin), ("izin_tertulis", "surat 12/2026"))

    def test_sumber_publik_menampilkan_status_izin(self):
        pastikan_sumber()
        u = User.objects.create_user("iz", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        self.client.force_login(u)
        r = self.client.get("/sumber-publik/")
        self.assertContains(r, "Izin penggunaan data")
        self.assertContains(r, "Lisensi terbuka")


class TepatWaktuTest(TestCase):
    def test_proporsi_ditanggapi_sebelum_tenggat(self):
        from datetime import timedelta

        from django.utils import timezone

        from .kinerja import kinerja
        from .models import Notifikasi, Sinyal, Wilayah
        w = Wilayah.objects.create(kode="3471", nama="Kota Yogyakarta", jenis="Kota", provinsi="DI Yogyakarta",
                                   geojson={"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]})
        s = Sinyal.objects.create(mode="publik", wilayah=w, tahun=2026, minggu=40)
        sk = timezone.now()
        def n(tenggat, tanggap=None, status="baru"):
            x = Notifikasi.objects.create(sinyal=s, wilayah=w, ke_domain="hewan", pesan="x", tenggat=tenggat, status=status,
                                          waktu_tanggapan=tanggap)
            Notifikasi.objects.filter(pk=x.pk).update(dibuat=sk - timedelta(hours=60))
        n(sk - timedelta(hours=10), sk - timedelta(hours=20), "ditanggapi")   # tepat waktu
        n(sk - timedelta(hours=10), sk - timedelta(hours=5), "ditanggapi")    # terlambat
        n(sk - timedelta(hours=10))                                           # lewat tenggat, belum ditanggapi
        n(sk + timedelta(hours=10))                                           # masih berjalan: tidak dinilai
        nilai = {i["nama"]: i["nilai"] for t in kinerja()["tahap"] for i in t["indikator"]}
        self.assertTrue(nilai["Ditanggapi sebelum tenggat (90 hari)"].endswith("(1 dari 3)"))
