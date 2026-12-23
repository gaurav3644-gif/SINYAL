"""Tinjauan mingguan, definisi sinyal kewaspadaan menurut rujukan, jenis sinyal, verifikasi dan respons."""
from datetime import timedelta

from django.contrib.auth.models import Group, User
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from . import aturan as AT
from . import kamus as KM
from . import tinjauan as TJ
from .models import KomentarTemuan, Notifikasi, ProfilKoordinasi, SelSkor, Sinyal, TinjauanMingguan, Wilayah
from .peran import ADMIN_ANALIS, VIEWER

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}


class DefinisiTest(SimpleTestCase):
    def test_setiap_aturan_punya_jenis_sah_dan_kamus_hanya_merujuk_aturan_ada(self):
        for a in AT.ATURAN:
            self.assertIn(a["jenis"], list(AT.JENIS_SINYAL) + ["komposit"], a["kode"])
        self.assertLessEqual(KM.semua_kode_aturan_dikamus(), AT.kode_terpakai())

    def test_hanya_aturan_bersumber_rujukan_disebut_kewaspadaan(self):
        resmi = {a["kode"] for a in AT.ATURAN if a["jenis"] == "kewaspadaan"}
        self.assertEqual(resmi, {"M3"})
        for a in AT.ATURAN:
            if a["jenis"] == "kewaspadaan":
                self.assertIn("Pedoman", a["sumber"])
            if a["status"] == AT.RANCANGAN:
                self.assertNotEqual(a["jenis"], "kewaspadaan", a["kode"])        # rancangan sendiri bukan alert

    def test_definisi_memuat_unsur_rujukan(self):
        d = AT.DEFINISI_SINYAL
        self.assertIn("ambang batas", d["definisi"])
        self.assertIn("KLB", d["bukan"])
        self.assertIn("diverifikasi", d["wajib"])
        self.assertIn("80%", d["indikator"])
        self.assertIn("24 jam", d["indikator"])
        self.assertIn("Pedoman SKDR", d["sumber"])

    def test_semua_istilah_glosarium_terdefinisi(self):
        istilah = {i for i, _ in KM.GLOSARIUM}
        for k in ("Sinyal kewaspadaan (alert)", "Sektor bersinyal", "Temuan lintas sektor", "Verifikasi", "Respons", "Tidak ada data"):
            self.assertIn(k, istilah)
        self.assertTrue(all(e["terbuka"] for e in KM.KAMUS))            # tiap pengertian mengaku apa yang masih terbuka


class TinjauanTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.a = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        cls.b = Wilayah.objects.create(kode="3201", nama="Kab. Bogor", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        for g in (ADMIN_ANALIS, VIEWER):
            Group.objects.get_or_create(name=g)
        cls.analis = User.objects.create_user("an", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get(name=ADMIN_ANALIS))
        cls.pembaca = User.objects.create_user("pb", password="x-Uji-12345")
        cls.pembaca.groups.add(Group.objects.get(name=VIEWER))
        alasan_a = {"manusia": ["Sentinel SARI 16 naik 2.0x dari minggu sebelumnya (8 menjadi 16) [M3]"], "hewan": [],
                    "lingkungan": ["Curah hujan 98.0 (z=2.1, di atas normal) [L1]"]}
        SelSkor.objects.create(mode="publik", wilayah=cls.a, tahun=2026, minggu=40, manusia_aktif=True, lingkungan_aktif=True, ada_data_manusia=True,
                               ada_data_lingkungan=True, ada_data_hewan=False, skor=2, alasan=alasan_a)
        SelSkor.objects.create(mode="publik", wilayah=cls.a, tahun=2026, minggu=39, manusia_aktif=True, lingkungan_aktif=True, ada_data_manusia=True,
                               ada_data_lingkungan=True, skor=2, alasan=alasan_a)
        SelSkor.objects.create(mode="publik", wilayah=cls.b, tahun=2026, minggu=40, manusia_aktif=True, hewan_aktif=True, ada_data_manusia=True,
                               ada_data_hewan=True, ada_data_lingkungan=True, skor=2,
                               alasan={"manusia": ["Sentinel ILI 30 > ambang 12.0 (historis rata-rata+2SD) [M1]"], "hewan": ["Wilayah sendiri: unggas: 3 mati mendadak [H1]"], "lingkungan": []})
        cls.sy_a = Sinyal.objects.create(mode="publik", wilayah=cls.a, tahun=2026, minggu=40)

    def test_temuan_memuat_bukti_jenis_dan_sektor_tanpa_data(self):
        d = TJ.susun("publik", 2026, 40)
        self.assertEqual(d["ringkas"]["n"], 2)
        bdg = next(b for b in d["baris"] if b["kode"] == "3273")
        self.assertEqual(bdg["sektor"], ["Manusia", "Lingkungan"])
        self.assertEqual(bdg["bukti"]["manusia"]["bukti"][0]["jenis"], "kewaspadaan")
        self.assertEqual(bdg["bukti"]["lingkungan"]["bukti"][0]["jenis"], "penyerta")
        self.assertTrue(bdg["ada_kewaspadaan"])
        self.assertEqual(bdg["bukti"]["hewan"]["status"], "tidak ada data")
        self.assertTrue(any("tidak ada data" in c and "hewan" in c for c in bdg["catatan_bukti"]))     # tidak ada data bukan berarti aman
        self.assertEqual({q[0] for q in bdg["pertanyaan"]}, {"M3", "L1"})

    def test_temuan_dipisah_bersumber_rujukan_dan_eksperimental(self):
        d = TJ.susun("publik", 2026, 40)
        self.assertEqual([b["kode"] for b in d["baris_resmi"]], ["3273"])             # memuat M3
        self.assertEqual([b["kode"] for b in d["baris_eksperimental"]], ["3201"])     # hanya M1 dan H1 (rancangan)
        self.client.force_login(self.pembaca)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40")
        self.assertContains(r, "Temuan bersumber rujukan (1)")
        self.assertContains(r, "Temuan eksperimental, belum bersumber rujukan resmi (1)")
        self.assertContains(r, "Kesenjangan rujukan per sektor")

    def test_tren_baru_dan_berlanjut(self):
        d = TJ.susun("publik", 2026, 40)
        t = {b["kode"]: b["tren"] for b in d["baris"]}
        self.assertEqual(t["3201"], "baru")
        self.assertEqual(t["3273"], "berlanjut 2 minggu")

    def test_ringkasan_dan_csv_mengikuti_wilayah_minggu_dan_host_aktif(self):
        luar = Wilayah.objects.create(kode="7171", nama="Kota Manado", jenis="Kota",
                                      provinsi="Sulawesi Utara", geojson=GEO)
        SelSkor.objects.create(mode="publik", wilayah=luar, tahun=2026, minggu=40, skor=2)
        self.client.force_login(self.analis)
        query = "/tinjauan/?tahun=2026&minggu=40&lingkup=prov:32"
        response = self.client.get(query, HTTP_HOST="127.0.0.1:8002")
        ringkasan = response.context["ringkasan_teks"]
        csv = self.client.get(query + "&format=csv").content.decode("utf-8-sig")
        for hasil in (ringkasan, csv):
            self.assertIn("Kota Bandung", hasil)
            self.assertNotIn("Kota Manado", hasil)
        self.assertIn("Wilayah: Provinsi Jawa Barat", ringkasan)
        self.assertIn("http://127.0.0.1:8002/wilayah/3273/", ringkasan)
        self.assertNotIn("127.0.0.1:8000", ringkasan)

        kosong = self.client.get(query.replace("minggu=40", "minggu=39").replace("prov:32", "prov:71"))
        self.assertContains(kosong, "Belum ada temuan untuk Provinsi Sulawesi Utara pada minggu ini.", count=1)
        self.assertNotContains(kosong, "Temuan bersumber rujukan (0)")
        self.assertNotIn("Kota Bandung", kosong.context["ringkasan_teks"])
        self.assertNotIn("Kota Manado", kosong.context["ringkasan_teks"])

    def test_narasi_menyebut_verifikasi_wajib(self):
        teks = " ".join(TJ.susun("publik", 2026, 40)["narasi"])
        self.assertIn("2 kab/kota", teks)
        self.assertIn("belum diverifikasi", teks)
        self.assertIn("wajib diverifikasi", teks)

    def test_tindak_lanjut_tertunda_dihitung(self):
        Notifikasi.objects.create(sinyal=self.sy_a, wilayah=self.a, ke_domain="hewan", pesan="x", tenggat=timezone.now() - timedelta(hours=2))
        d = TJ.susun("publik", 2026, 40)
        self.assertEqual(d["ringkas"]["n_lewat"], 1)
        bdg = next(b for b in d["baris"] if b["kode"] == "3273")
        self.assertEqual(bdg["notif"]["lewat"], 1)

    def test_verifikasi_tercatat_dan_tampil(self):
        self.client.force_login(self.analis)
        r = self.client.post(f"/sinyal/{self.sy_a.pk}/status/", {"status": "ditinjau", "catatan": "dicek", "hasil_verifikasi": "benar",
                                                             "upaya": "PE dilakukan", "rencana_tindak_lanjut": "pantau 2 minggu"})
        self.assertEqual(r.status_code, 200)
        s = Sinyal.objects.get(pk=self.sy_a.pk)
        self.assertEqual((s.hasil_verifikasi, s.upaya), ("benar", "PE dilakukan"))
        self.assertIsNotNone(s.waktu_verifikasi)
        d = TJ.susun("publik", 2026, 40)
        self.assertEqual(next(b for b in d["baris"] if b["kode"] == "3273")["verifikasi_kode"], "benar")
        self.assertEqual(d["ringkas"]["n_belum_diverifikasi"], 1)
        self.assertEqual(self.client.post(f"/sinyal/{self.sy_a.pk}/status/", {"status": "ditinjau", "hasil_verifikasi": "ngawur"}).status_code, 400)

    def test_halaman_csv_dan_catatan_rapat(self):
        self.client.force_login(self.pembaca)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40")
        self.assertContains(r, "Kota Bandung")
        self.assertContains(r, "Sinyal kewaspadaan (alert)")
        self.assertContains(r, "Pertanyaan verifikasi (draf, bukan SOP)")
        self.assertNotContains(r, 'name="keputusan"')                 # pembaca tidak dapat mencatat
        self.assertEqual(self.client.post("/tinjauan/catat/", {"tahun": 2026, "minggu": 40}).status_code, 403)
        csv = self.client.get("/tinjauan/?tahun=2026&minggu=40&format=csv")
        self.assertIn("Kota Bandung", csv.content.decode("utf-8-sig"))
        self.client.force_login(self.analis)
        self.assertContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), 'name="keputusan"')
        self.client.post("/tinjauan/catat/", {"tahun": 2026, "minggu": 40, "keputusan": "Dinkes verifikasi 48 jam", "peserta": "Dinkes, Keswan"})
        self.assertEqual(TinjauanMingguan.objects.get(tahun=2026, minggu=40).keputusan, "Dinkes verifikasi 48 jam")

    def test_metode_memuat_definisi_dan_kamus(self):
        self.client.force_login(self.pembaca)
        r = self.client.get("/tentang/")
        self.assertContains(r, 'id="kamus"')
        self.assertContains(r, "melebihi nilai ambang batas")
        self.assertContains(r, "Draf, belum matang")


class KolaborasiTest(TestCase):
    """Koordinasi dan komunikasi yang menonjol: strip, diskusi per temuan, dan ringkasan siap kirim."""

    @classmethod
    def setUpTestData(cls):
        cls.w = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat", geojson=GEO)
        cls.lain = Wilayah.objects.create(kode="3201", nama="Kab. Bogor", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        SelSkor.objects.create(mode="publik", wilayah=cls.w, tahun=2026, minggu=40, manusia_aktif=True, hewan_aktif=True, ada_data_manusia=True, ada_data_hewan=True,
                               skor=2, alasan={"manusia": ["Sentinel SARI 16 naik 2.0x dari minggu sebelumnya (8 menjadi 16) [M3]"], "hewan": ["Wilayah sendiri: unggas: 1 lab positif [H3]"], "lingkungan": []})
        cls.sy = Sinyal.objects.create(mode="publik", wilayah=cls.w, tahun=2026, minggu=40)
        cls.dinkes = User.objects.create_user("dk", password="x-Uji-12345")
        cls.dinkes.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        p = ProfilKoordinasi.objects.create(pengguna=cls.dinkes, domain="manusia")
        p.wilayah.add(cls.w)
        cls.luar = User.objects.create_user("lr", password="x-Uji-12345")
        cls.luar.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        p2 = ProfilKoordinasi.objects.create(pengguna=cls.luar, domain="hewan")
        p2.wilayah.add(cls.lain)
        cls.polos = User.objects.create_user("pl", password="x-Uji-12345")
        cls.polos.groups.add(Group.objects.get_or_create(name=VIEWER)[0])
        cls.analis = User.objects.create_user("an2", password="x-Uji-12345")
        cls.analis.groups.add(Group.objects.get_or_create(name=ADMIN_ANALIS)[0])

    def test_koordinator_sektor_dapat_berdiskusi_dan_semua_melihat(self):
        self.client.force_login(self.dinkes)
        r = self.client.post("/tinjauan/komentar/", {"sinyal": self.sy.pk, "isi": "Mohon Keswan cek kematian unggas di sekitar RS sentinel"})
        self.assertEqual(r.status_code, 302)
        k = KomentarTemuan.objects.get()
        self.assertEqual((k.domain, k.pengguna.username), ("manusia", "dk"))
        self.client.force_login(self.polos)                                    # pembaca tanpa penugasan tetap dapat MEMBACA diskusi
        self.assertContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Mohon Keswan cek kematian unggas")

    def test_diskusi_ditolak_untuk_wilayah_di_luar_penugasan_dan_tanpa_penugasan(self):
        for u in (self.luar, self.polos):
            self.client.force_login(u)
            self.assertEqual(self.client.post("/tinjauan/komentar/", {"sinyal": self.sy.pk, "isi": "x"}).status_code, 403, u.username)
        self.assertEqual(KomentarTemuan.objects.count(), 0)

    def test_formulir_diskusi_hanya_untuk_yang_berhak(self):
        self.client.force_login(self.polos)
        self.assertNotContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Kirim ke diskusi")
        self.client.force_login(self.dinkes)
        self.assertContains(self.client.get("/tinjauan/?tahun=2026&minggu=40"), "Kirim ke diskusi")

    def test_ringkasan_siap_kirim_agregat_dan_tautan_kanal(self):
        self.client.force_login(self.polos)
        r = self.client.get("/tinjauan/?tahun=2026&minggu=40")
        self.assertContains(r, "Ringkasan siap kirim")
        self.assertContains(r, "Temuan lintas sektor (dua sektor bersinyal atau lebih)")
        self.assertContains(r, "mailto:")
        self.assertContains(r, "https://wa.me/?text=")

    def test_strip_koordinasi_tampil_di_peta_dan_menyebut_notifikasi_untuk_koordinator(self):
        Notifikasi.objects.create(sinyal=self.sy, wilayah=self.w, ke_domain="manusia", pesan="x", tenggat=timezone.now() - timedelta(hours=1))
        self.client.force_login(self.dinkes)
        r = self.client.get("/")
        self.assertContains(r, "Ruang koordinasi")
        self.assertContains(r, "temuan lintas sektor untuk ditinjau")
        self.assertContains(r, "lewat tenggat belum ditanggapi")
        self.assertContains(r, "Buka tinjauan temuan")
        self.client.force_login(self.polos)                                      # tanpa penugasan: tanpa angka kotak masuk
        self.assertNotContains(self.client.get("/"), "notifikasi baru untuk Anda")

    def test_menu_utama_lima_kelompok_berurutan_menurut_alur_kerja(self):
        self.client.force_login(self.dinkes)
        h = self.client.get("/").content.decode()
        nav = h[h.index('aria-label="Menu utama"'):h.index("</nav>")]
        urut = [nav.index(f"<summary>{k}") for k in ("Data", "Kelola")]
        self.assertEqual(urut, sorted(urut))
        for tautan in ("Peta sinyal", "Tinjauan temuan", "Koordinasi", "Kelengkapan pelaporan", "Sumber data publik", "Evaluasi surveilans", "Ekspor"):
            self.assertIn(tautan, nav)
        self.assertNotIn("Log audit", nav)                      # hanya untuk yang berhak
        self.assertNotIn("Hak akses", nav)

    def test_menu_menyesuaikan_izin_dan_menandai_kelompok_aktif(self):
        self.client.force_login(self.analis)
        h = self.client.get("/tinjauan/").content.decode()
        nav = h[h.index('aria-label="Menu utama"'):h.index("</nav>")]
        self.assertIn("Log audit", nav)
        self.assertIn("Unggah data", nav)
        self.assertRegex(nav, r'menu-langsung on" href="/tinjauan/">Tinjauan temuan')
        self.client.force_login(self.polos)
        self.assertNotIn("Unggah data", self.client.get("/").content.decode()[:20000].split("</nav>")[0])

    def test_halaman_prakiraan_terpisah_dan_metode_menautkannya(self):
        self.client.force_login(self.polos)
        r = self.client.get("/prakiraan/")
        self.assertContains(r, "Prakiraan")
        self.assertContains(r, "Eksperimental")
        self.assertContains(r, "Protokol (versi")
        m = self.client.get("/tentang/")
        self.assertContains(m, 'href="/prakiraan/"')
        self.assertNotContains(m, "Riwayat perubahan protokol")
