"""Uji dukungan keputusan: peringatan kualitas data, saran tindak lanjut (dummy/SOP), dan ringkasan email. Tanpa jaringan.
Jalankan: python manage.py test surveilans.test_dukungan
"""
import json
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib.auth.models import User
from django.core import mail
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from . import dukungan as D
from .models import AuditLog, DataManusia, SelSkor, Sinyal, Wilayah
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[106.0, -7.0], [107.0, -7.0], [107.0, -6.0], [106.0, -6.0], [106.0, -7.0]]]}
T = 2026


class DasarDukungan(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for kode, nama, prov in (("3273", "Kota Bandung", "Jawa Barat"), ("3674", "Kota Tangerang Selatan", "Banten"),
                                 ("3171", "Jakarta Pusat", "DKI Jakarta")):
            Wilayah.objects.create(kode=kode, nama=nama, jenis="Kota", provinsi=prov, geojson=GEO)
        # sentinel: W30..W41 ketiganya melapor; W42 hanya dua (kab/kota ketiga belum masuk)
        for m in range(30, 43):
            for kode in ("3273", "3674", "3171"):
                if m == 42 and kode == "3171":
                    continue
                DataManusia.objects.create(wilayah_id=kode, tahun=T, minggu=m, sumber_id="sentinel_pkm",
                                           jumlah_ili=10, spesimen_diperiksa=10)
        cls.s3 = cls.sel("3273", 3, True, True, True)
        cls.s2a = cls.sel("3674", 2, True, False, True)
        cls.s2b = cls.sel("3171", 2, True, True, False)

    @classmethod
    def sel(cls, kode, skor, m, h, l, minggu=42, mode="publik"):
        alasan = {"manusia": ["Sentinel ILI 16 > ambang 6,4"] if m else [], "hewan": ["unggas: HPAI 1 kejadian"] if h else [],
                  "lingkungan": ["CHIRPS curah hujan z=2,1"] if l else []}
        s = SelSkor.objects.create(mode=mode, wilayah_id=kode, tahun=T, minggu=minggu, skor=skor, manusia_aktif=m,
                                   hewan_aktif=h, lingkungan_aktif=l, ada_data_manusia=True, alasan=alasan)
        Sinyal.objects.create(mode=mode, wilayah_id=kode, tahun=T, minggu=minggu)
        return s


class KualitasDataTest(DasarDukungan):
    def test_dua_minggu_terakhir_sementara(self):
        self.assertEqual(D.minggu_data_terakhir("publik"), (T, 42))
        self.assertEqual(D.minggu_sementara("publik"), {(T, 42), (T, 41)})

    def test_minggu_terbaru_dengan_cakupan_rendah_diberi_peringatan(self):
        q = D.kualitas_minggu("publik", T, 42)
        self.assertTrue(q["sementara"])
        teks = " ".join(q["pesan"])
        self.assertIn("SEMENTARA", teks)
        self.assertIn("baru 2 kab/kota melapor (67%", teks)
        c = q["cakupan"][0]
        self.assertEqual((c["kode"], c["n"], c["ref"], c["rendah"]), ("sentinel_pkm", 2, 3, True))

    def test_minggu_lama_lengkap_tanpa_peringatan(self):
        q = D.kualitas_minggu("publik", T, 38)
        self.assertFalse(q["sementara"])
        self.assertEqual(q["pesan"], [])

    @override_settings(MINGGU_SEMENTARA=0)
    def test_sementara_dapat_dimatikan(self):
        self.assertEqual(D.minggu_sementara("publik"), set())

    def test_sumber_yang_jarang_melapor_tidak_diperingatkan(self):
        # sumber 'size': hanya 1 kab/kota melapor pada W38-W41, lalu 0 pada W42 -> median 1 < 3: tidak dinilai
        for m in range(38, 42):
            DataManusia.objects.create(wilayah_id="3273", tahun=T, minggu=m, sumber_id="size", jumlah_sari=1)
        q = D.kualitas_minggu("publik", T, 42)
        size = next(c for c in q["cakupan"] if c["kode"] == "size")
        self.assertEqual((size["n"], size["ref"]), (0, 1))
        self.assertIsNone(size["pct"])
        self.assertFalse(size["rendah"])
        self.assertNotIn("SIZE", " ".join(q["pesan"]))

    def test_tanpa_pembanding_tidak_dinilai(self):
        q = D.kualitas_minggu("publik", T, 30)     # tidak ada 4 minggu sebelumnya di basis data
        self.assertIsNone(q["cakupan"][0]["pct"])
        self.assertFalse(q["cakupan"][0]["rendah"])

    def test_sintetis_dan_publik_tidak_tercampur(self):
        DataManusia.objects.update(is_sintetis=True)
        self.assertEqual(D.minggu_data_terakhir("sintetis"), (T, 42))


class SaranTest(DasarDukungan):
    def berkas(self, disahkan, tambahan=None):
        d = {"disahkan": disahkan, "status": "SOP uji", "umum": ["U1"], "lapisan": {"manusia": ["M1"], "hewan": ["H1"],
             "lingkungan": ["L1"]}, "kombinasi": {"manusia+hewan": ["MH"], "manusia+hewan+lingkungan": ["MHL"]}}
        d.update(tambahan or {})
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(d, f)
        f.close()
        self.addCleanup(lambda: Path(f.name).unlink(missing_ok=True))
        return f.name

    def test_bawaan_data_nyata_tidak_menampilkan_langkah(self):
        s = D.saran(True, False, False, mode="publik")
        self.assertEqual(s["langkah"], [])
        self.assertIn("belum ada SOP tervalidasi", s["catatan"])
        self.assertEqual(s["status"], "BELUM TERSEDIA")

    def test_bawaan_berkas_adalah_dummy_dan_belum_disahkan(self):
        d = D.muat_saran()
        self.assertIs(d["disahkan"], False)
        self.assertIn("DUMMY", d["status"])

    def test_sintetis_menampilkan_dummy_berlabel_contoh(self):
        s = D.saran(True, True, False, mode="sintetis")
        self.assertTrue(s["langkah"])
        self.assertIn("CONTOH", s["status"])
        self.assertEqual(s["catatan"], "")

    def test_disahkan_menampilkan_langkah_pada_data_nyata(self):
        with override_settings(SARAN_BERKAS=self.berkas(True)):
            s = D.saran(True, True, False, mode="publik")
        self.assertEqual(s["langkah"], ["U1", "M1", "H1", "MH"])
        self.assertEqual(s["status"], "SOP uji")

    def test_tiga_lapisan_memakai_kombinasi_penuh(self):
        with override_settings(SARAN_BERKAS=self.berkas(True)):
            s = D.saran(True, True, True, mode="publik")
        self.assertEqual(s["langkah"], ["U1", "M1", "H1", "L1", "MHL"])

    def test_satu_lapisan_tanpa_kombinasi(self):
        with override_settings(SARAN_BERKAS=self.berkas(True)):
            self.assertEqual(D.saran(False, False, True, mode="publik")["langkah"], ["U1", "L1"])

    def test_tanpa_lapisan_aktif_atau_dimatikan_tidak_ada_saran(self):
        self.assertIsNone(D.saran(False, False, False, mode="sintetis"))
        with override_settings(SARAN_AKTIF=False):
            self.assertIsNone(D.saran(True, True, True, mode="sintetis"))

    def test_berkas_rusak_atau_hilang_kembali_ke_bawaan_aman(self):
        with override_settings(SARAN_BERKAS="/tidak/ada/berkas.json"):
            s = D.saran(True, False, False, mode="publik")
        self.assertEqual(s["langkah"], [])        # bawaan internal tidak pernah 'disahkan'

    def test_skor_di_bawah_dua_tanpa_saran(self):
        s0 = SelSkor(mode="publik", wilayah_id="3273", tahun=T, minggu=1, skor=1, manusia_aktif=True)
        self.assertIsNone(D.saran_sel(s0))


class RingkasanTest(DasarDukungan):
    def test_ringkasan_dikelompokkan_per_provinsi_dan_berurut_skor(self):
        r = D.ringkasan_mingguan("publik", T, 42)
        self.assertEqual(list(r["provinsi"]), ["Banten", "DKI Jakarta", "Jawa Barat"])
        self.assertEqual(r["provinsi"]["Jawa Barat"][0]["skor"], 3)
        self.assertEqual(r["provinsi"]["Jawa Barat"][0]["lapisan"], ["manusia", "hewan", "lingkungan"])
        self.assertTrue(r["kualitas"]["sementara"])

    def test_teks_memuat_peringatan_penafian_dan_tautan(self):
        r = D.ringkasan_mingguan("publik", T, 42)
        teks = D.susun_teks(r, "https://dash.contoh/")
        self.assertIn("3 kab/kota (1 prioritas)", teks)
        self.assertIn("alat PENAPISAN", teks)
        self.assertIn("PERINGATAN KUALITAS DATA", teks)
        self.assertIn("SEMENTARA", teks)
        self.assertIn("https://dash.contoh/wilayah/3273/", teks)
        self.assertIn("belum ada SOP tervalidasi", teks)          # data nyata, SOP belum dipasang
        self.assertNotIn("Periksa kualitas data sumber", teks)    # langkah dummy tidak bocor ke data nyata

    def test_tanpa_sinyal(self):
        r = D.ringkasan_mingguan("publik", T, 30)
        self.assertIn("Tidak ada temuan lintas sektor", D.susun_teks(r))


class PerintahKirimTest(DasarDukungan):
    def jalankan(self, *args):
        out = StringIO()
        call_command("kirim_ringkasan", *args, stdout=out)
        return out.getvalue()

    def test_bawaan_dry_run_tidak_mengirim(self):
        teks = self.jalankan("--penerima", "a@contoh.go.id")
        self.assertEqual(mail.outbox, [])
        self.assertIn("DRY-RUN", teks)
        self.assertIn("Kota Bandung", teks)

    def test_kirim_satu_email_dicatat_dan_tidak_ganda(self):
        self.jalankan("--kirim", "--penerima", "a@contoh.go.id", "b@contoh.go.id")
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(sorted(m.to), ["a@contoh.go.id", "b@contoh.go.id"])
        self.assertIn("3 sinyal", m.subject)
        self.assertIn("2026-W42", m.subject)
        log = AuditLog.objects.get(aksi="ringkasan_terkirim")
        self.assertNotIn("a@contoh", log.objek)               # alamat tidak disimpan di log, hanya hash
        teks = self.jalankan("--kirim", "--penerima", "a@contoh.go.id", "b@contoh.go.id")
        self.assertEqual(len(mail.outbox), 1)                 # tidak terkirim ulang
        self.assertIn("Dilewati", teks)
        self.jalankan("--kirim", "--paksa", "--penerima", "a@contoh.go.id", "b@contoh.go.id")
        self.assertEqual(len(mail.outbox), 2)

    @override_settings(RINGKASAN_PENERIMA=["pusat@contoh.go.id"],
                       RINGKASAN_PENERIMA_PROVINSI={"32": ["dinkes-jabar@contoh.go.id"]})
    def test_penerima_per_provinsi(self):
        self.jalankan("--kirim")
        para = {tuple(m.to): m for m in mail.outbox}
        self.assertEqual(len(mail.outbox), 2)
        jabar = para[("dinkes-jabar@contoh.go.id",)]
        self.assertIn("Kota Bandung", jabar.body)
        self.assertNotIn("Jakarta Pusat", jabar.body)          # provinsi lain tidak ikut ke penerima provinsi
        pusat = para[("pusat@contoh.go.id",)]
        self.assertIn("Jakarta Pusat", pusat.body)
        self.assertNotIn("Kota Bandung", pusat.body)

    def test_tanpa_penerima_hanya_menampilkan(self):
        teks = self.jalankan("--kirim")
        self.assertIn("Tidak ada penerima", teks)
        self.assertEqual(mail.outbox, [])

    def test_minggu_tanpa_sinyal_tidak_mengirim(self):
        teks = self.jalankan("--minggu", "2026-30", "--kirim", "--penerima", "a@contoh.go.id")
        self.assertIn("tidak ada email yang dikirim", teks)
        self.assertEqual(mail.outbox, [])

    def test_format_minggu_salah(self):
        from django.core.management.base import CommandError
        with self.assertRaises(CommandError):
            self.jalankan("--minggu", "minggu-ini")


class TampilanTest(DasarDukungan):
    def setUp(self):
        u = User.objects.create_superuser("uji", "u@contoh.go.id", "kata-sandi-uji-123")
        self.c = Client()
        self.c.force_login(u)

    def test_api_peta_memuat_kualitas_dan_saran(self):
        d = self.c.get(reverse("api_peta"), {"tahun": T, "minggu": 42}).json()
        self.assertTrue(d["kualitas"]["sementara"])
        self.assertIn("SEMENTARA", d["kualitas"]["pesan"][0])
        self.assertEqual(d["props"]["3273"]["saran"]["langkah"], [])           # data nyata: SOP belum dipasang
        self.assertIn("belum ada SOP", d["props"]["3273"]["saran"]["catatan"])

    def test_api_peta_minggu_lama_tanpa_peringatan(self):
        SelSkor.objects.create(mode="publik", wilayah_id="3273", tahun=T, minggu=38, skor=0)
        d = self.c.get(reverse("api_peta"), {"tahun": T, "minggu": 38}).json()
        self.assertFalse(d["kualitas"]["sementara"])
        self.assertEqual(d["kualitas"]["pesan"], [])
        self.assertIsNone(d["props"]["3273"]["saran"])

    def test_halaman_sinyal_menandai_sementara_dan_menampilkan_catatan_saran(self):
        html = self.c.get(reverse("sinyal")).content.decode()
        self.assertIn("sementara", html)
        self.assertIn("Saran tindak lanjut", html)
        self.assertIn("belum ada SOP tervalidasi", html)
