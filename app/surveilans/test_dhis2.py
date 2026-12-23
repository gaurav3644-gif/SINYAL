"""Kontrak data dan konektor DHIS2 (baca saja) dengan respons tiruan: tanpa jaringan, tanpa data nyata."""
import json
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, TestCase, override_settings

from .konektor import KONEKTOR
from .konektor import dhis2 as D
from .konektor.dasar import GagalAmbil
from .konektor.kontrak import BarisKontrak, agregasikan, periksa_indikator
from .models import AuditLog, DataHewan, DataLingkungan, DataManusia, TarikanData, Wilayah
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
TOKEN = "d2pat_RAHASIA_JANGAN_BOCOR_0123456789"


def tulis_pemetaan(tmp, **ubah):
    isi = {"versi": 1, "data_set": ["DS1"], "unit_organisasi_akar": "AKAR", "unit_dari_kode": True,
           "unit_organisasi": {"OU_B": "3201"},
           "indikator": [{"data_element": "DE_ILI", "indikator": "ili_kasus"},
                         {"data_element": "DE_SARI", "indikator": "sari_kasus", "kategori": "TOTAL"},
                         {"data_element": "DE_MATI", "indikator": "hewan_mati_mendadak", "spesies": "unggas"},
                         {"data_element": "DE_HUJAN", "indikator": "curah_hujan_mm"}]}
    isi.update(ubah)
    p = Path(tmp) / "peta.json"
    p.write_text(json.dumps(isi), encoding="utf-8")
    return str(p)


class KontrakTest(SimpleTestCase):
    def test_indikator_hewan_wajib_spesies_dan_yang_lain_tidak_boleh(self):
        self.assertTrue(periksa_indikator("hewan_mati_mendadak"))
        self.assertEqual(periksa_indikator("hewan_mati_mendadak", "unggas"), [])
        self.assertTrue(periksa_indikator("ili_kasus", "unggas"))
        self.assertTrue(periksa_indikator("tidak_ada"))

    def test_agregasi_jumlah_untuk_cacah_dan_rata_rata_untuk_lingkungan(self):
        b = [BarisKontrak("3201", 2026, 10, "ili_kasus", 3), BarisKontrak("3201", 2026, 10, "ili_kasus", 4),
             BarisKontrak("3201", 2026, 10, "curah_hujan_mm", 10), BarisKontrak("3201", 2026, 10, "curah_hujan_mm", 30)]
        h = {x.indikator: x.nilai for x in agregasikan(b)}
        self.assertEqual((h["ili_kasus"], h["curah_hujan_mm"]), (7, 20))


class PemetaanTest(SimpleTestCase):
    def test_pemetaan_sah(self):
        with tempfile.TemporaryDirectory() as t:
            pm = D.muat_pemetaan(tulis_pemetaan(t))
        self.assertEqual(pm["akar"], "AKAR")
        self.assertIn("DE_ILI", pm["pemetaan"])

    def test_kesalahan_dilaporkan_sekaligus(self):
        with tempfile.TemporaryDirectory() as t:
            jalur = tulis_pemetaan(t, indikator=[{"data_element": "X", "indikator": "ngawur"},
                                                {"data_element": "Y", "indikator": "hewan_sakit"}], unit_organisasi={"A": "12"})
            with self.assertRaises(D.GalatPemetaan) as c:
                D.muat_pemetaan(jalur)
        pesan = str(c.exception)
        self.assertIn("ngawur", pesan)
        self.assertIn("spesies", pesan)
        self.assertIn("kode Kemendagri", pesan)

    def test_berkas_tidak_ada(self):
        with self.assertRaises(D.GalatPemetaan):
            D.muat_pemetaan("/tidak/ada.json")

    def test_alamat_wajib_https(self):
        D.periksa_alamat("https://dhis2.contoh.go.id")
        D.periksa_alamat("http://localhost:8080")
        with self.assertRaises(D.GalatPemetaan):
            D.periksa_alamat("http://dhis2.contoh.go.id")
        D.periksa_alamat("http://dhis2.contoh.go.id", izinkan_http=True)

    def test_periode_mingguan(self):
        self.assertEqual(D.ke_minggu("2026W10"), (2026, 10))
        self.assertIsNone(D.ke_minggu("202610"))        # bulanan
        self.assertIsNone(D.ke_minggu("2026WedW10"))    # mingguan Rabu
        self.assertIsNone(D.ke_minggu("2026W60"))


def respons(*nilai):
    return json.dumps({"dataValues": [dict(zip(("dataElement", "period", "orgUnit", "categoryOptionCombo", "value", "storedBy"), v))
                                      for v in nilai]}).encode()


class KonektorTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for kode, nama in (("3201", "Kab. Bogor"), ("3273", "Kota Bandung")):
            Wilayah.objects.create(kode=kode, nama=nama, jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)

    def _jalankan(self, tmp, data_dv, **setelan):
        """Jalankan konektor dengan Pengambil.ambil dipalsukan: pemanggilan unit organisasi lalu dataValueSets."""
        panggilan = []

        def palsu(self_, url, params=None, **kw):
            panggilan.append((url, params, dict(self_.sesi.headers), kw))
            if url.endswith("organisationUnits.json"):
                return json.dumps({"organisationUnits": [{"id": "OU_A", "code": "3273"}, {"id": "OU_X", "code": "9999"}]}).encode(), None
            return data_dv, None

        pengaturan = dict(DHIS2_URL="https://dhis2.contoh.go.id", DHIS2_TOKEN=TOKEN, DHIS2_PEMETAAN=tulis_pemetaan(tmp),
                          DHIS2_MINGGU_AWAL=2, DHIS2_ARSIP=False, DHIS2_IZINKAN_HTTP=False)
        pengaturan.update(setelan)
        with override_settings(**pengaturan), mock.patch("surveilans.konektor.dasar.Pengambil.ambil", palsu):
            t = KONEKTOR["dhis2"]().jalankan()
        return t, panggilan

    def test_data_masuk_lewat_kontrak_ke_tiga_lapisan(self):
        dv = respons(("DE_ILI", "2026W10", "OU_A", "TOTAL", "12", "budi"), ("DE_ILI", "2026W10", "OU_B", "TOTAL", "7", "budi"),
                     ("DE_SARI", "2026W10", "OU_A", "TOTAL", "3", ""), ("DE_SARI", "2026W10", "OU_A", "LAKI", "99", ""),   # kategori lain disaring
                     ("DE_MATI", "2026W10", "OU_B", "X", "5", ""), ("DE_HUJAN", "2026W10", "OU_A", "X", "42.5", ""))
        with tempfile.TemporaryDirectory() as tmp:
            t, _ = self._jalankan(tmp, dv)
        self.assertEqual(t.status, "berhasil", t.galat)
        m = {d.wilayah_id: d for d in DataManusia.objects.filter(sumber_id="dhis2_manusia")}
        self.assertEqual((m["3273"].jumlah_ili, m["3273"].jumlah_sari, m["3201"].jumlah_ili), (12, 3, 7))
        self.assertEqual(DataHewan.objects.get(sumber_id="dhis2_hewan").jumlah_mati_mendadak, 5)
        self.assertEqual(DataLingkungan.objects.get(sumber_id="dhis2_lingkungan").curah_hujan_mm, 42.5)
        self.assertFalse(DataManusia.objects.filter(is_sintetis=True).exists())

    def test_idempoten_dan_hanya_kolom_yang_diisi_diperbarui(self):
        dv = respons(("DE_ILI", "2026W10", "OU_A", "TOTAL", "12", ""))
        with tempfile.TemporaryDirectory() as tmp:
            self._jalankan(tmp, dv)
            DataManusia.objects.filter(wilayah_id="3273").update(jumlah_sari=8)       # nilai lain tidak boleh tertimpa
            self._jalankan(tmp, respons(("DE_ILI", "2026W10", "OU_A", "TOTAL", "15", "")))
        d = DataManusia.objects.get(wilayah_id="3273", sumber_id="dhis2_manusia")
        self.assertEqual((d.jumlah_ili, d.jumlah_sari), (15, 8))
        self.assertEqual(DataManusia.objects.filter(wilayah_id="3273").count(), 1)

    def test_dilewati_dan_dilaporkan_bukan_diam_diam(self):
        dv = respons(("DE_ILI", "202610", "OU_A", "TOTAL", "1", ""),          # periode bulanan
                     ("DE_ILI", "2026W10", "OU_TIDAK_ADA", "TOTAL", "1", ""),   # unit tanpa pemetaan
                     ("DE_ILI", "2026W10", "OU_X", "TOTAL", "1", ""),           # kode 9999 tidak ada di master
                     ("DE_ILI", "2026W10", "OU_A", "TOTAL", "abc", ""),         # bukan angka
                     ("DE_ILI", "2026W10", "OU_A", "TOTAL", "-4", ""),          # negatif: ditolak validasi
                     ("DE_LAIN", "2026W10", "OU_A", "TOTAL", "5", ""))          # data element di luar pemetaan
        with tempfile.TemporaryDirectory() as tmp:
            t, _ = self._jalankan(tmp, dv)
        self.assertEqual(t.status, "sebagian")
        d = t.detail
        self.assertEqual((d["periode_selain_mingguan"], d["unit_tanpa_pemetaan"], d["nilai_bukan_angka"], d["di_luar_pemetaan"]), (1, 1, 1, 1))
        self.assertEqual(d["kode_di_luar_master"], ["9999"])
        self.assertEqual(DataManusia.objects.count(), 0)

    def test_token_lewat_header_dan_tidak_pernah_bocor(self):
        dv = respons(("DE_ILI", "202610", "OU_A", "TOTAL", "1", ""))
        with tempfile.TemporaryDirectory() as tmp:
            t, panggilan = self._jalankan(tmp, dv)
        for url, params, header, kw in panggilan:
            self.assertEqual(header.get("Authorization"), f"ApiToken {TOKEN}")
            self.assertNotIn(TOKEN, url + json.dumps(params or {}))
            self.assertFalse(kw.get("arsipkan"))                                  # respons mentah tidak diarsipkan bawaan
        semua = json.dumps([t.galat, t.detail]) + json.dumps(list(AuditLog.objects.values_list("detail", flat=True)), default=str)
        self.assertNotIn(TOKEN, semua)

    def test_nama_pengguna_pada_respons_tidak_tersimpan(self):
        dv = respons(("DE_ILI", "2026W10", "OU_A", "TOTAL", "12", "budi.santoso"))
        with tempfile.TemporaryDirectory() as tmp:
            t, _ = self._jalankan(tmp, dv)
        self.assertNotIn("budi", json.dumps(t.detail) + json.dumps(t.galat))
        self.assertNotIn("budi", json.dumps(list(DataManusia.objects.values()), default=str))

    def test_http_ditolak_dan_token_tidak_terkirim(self):
        with tempfile.TemporaryDirectory() as tmp:
            t, panggilan = self._jalankan(tmp, respons(), DHIS2_URL="http://dhis2.contoh.go.id")
        self.assertEqual(t.status, "gagal")
        self.assertEqual(panggilan, [])
        self.assertIn("https", " ".join(t.galat))

    def test_belum_dikonfigurasi_dilewati_tanpa_galat(self):
        with tempfile.TemporaryDirectory() as tmp:
            t, panggilan = self._jalankan(tmp, respons(), DHIS2_URL="", DHIS2_TOKEN="")
        self.assertEqual((t.status, panggilan), ("berhasil", []))
        self.assertIn("dilewati", t.detail)

    def test_pemetaan_rusak_menggagalkan_dengan_pesan_jelas(self):
        with tempfile.TemporaryDirectory() as tmp:
            t, _ = self._jalankan(tmp, respons(), DHIS2_PEMETAAN=str(Path(tmp) / "tidak_ada.json"))
        self.assertEqual(t.status, "gagal")
        self.assertIn("pemetaan", " ".join(t.galat).lower())

    def test_nilai_pecahan_untuk_cacah_ditolak_jelas(self):
        dv = respons(("DE_ILI", "2026W10", "OU_A", "TOTAL", "2.5", ""))
        with tempfile.TemporaryDirectory() as tmp:
            t, _ = self._jalankan(tmp, dv)
        self.assertEqual(t.status, "gagal")
        self.assertIn("bilangan bulat", " ".join(t.galat))

    def test_sumber_dhis2_terdaftar_dengan_lisensi(self):
        from .konektor import catatan_lisensi
        for k in ("dhis2_manusia", "dhis2_hewan", "dhis2_lingkungan"):
            self.assertIn("bukan data publik", catatan_lisensi(k).lower())


class HttpTiruanTest(TestCase):
    """Jalur HTTP sungguhan (requests -> server DHIS2 tiruan lokal di port acak): tanpa data nyata dan tanpa kredensial siapa pun."""

    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for kode, nama in (("3201", "Kab. Bogor"), ("3273", "Kota Bandung")):
            Wilayah.objects.create(kode=kode, nama=nama, jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)

    def _server(self, token):
        import importlib.util
        import threading
        from http.server import HTTPServer
        jalur = Path(__file__).resolve().parent.parent / "alat" / "dhis2_tiruan.py"
        spek = importlib.util.spec_from_file_location("dhis2_tiruan", jalur)
        modul = importlib.util.module_from_spec(spek)
        spek.loader.exec_module(modul)
        srv = HTTPServer(("127.0.0.1", 0), modul.buat(token))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)      # cleanup berjalan terbalik: shutdown dulu, baru tutup soket
        self.addCleanup(srv.shutdown)
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def _pemetaan(self):
        jalur = Path(__file__).resolve().parent.parent / "data" / "dhis2_pemetaan.tiruan.json"
        self.assertTrue(jalur.exists())
        return str(jalur)

    def test_tarik_penuh_lewat_http(self):
        alamat = self._server("token-uji-http")
        with override_settings(DHIS2_URL=alamat, DHIS2_TOKEN="token-uji-http", DHIS2_PEMETAAN=self._pemetaan(), DHIS2_MINGGU_AWAL=3,
                               DHIS2_ARSIP=False, DHIS2_IZINKAN_HTTP=False):
            t = KONEKTOR["dhis2"]().jalankan()
        self.assertEqual(t.status, "sebagian", t.galat)             # sebagian: ada unit tanpa pemetaan dan periode bulanan (sengaja)
        self.assertGreater(DataManusia.objects.filter(sumber_id="dhis2_manusia").count(), 0)
        self.assertGreater(DataHewan.objects.filter(sumber_id="dhis2_hewan").count(), 0)
        self.assertGreater(DataLingkungan.objects.filter(sumber_id="dhis2_lingkungan").count(), 0)
        self.assertNotIn(99, [d.jumlah_sari for d in DataManusia.objects.all() if d.jumlah_sari])     # kategori LAKI disaring
        self.assertEqual(t.detail["unit_tanpa_pemetaan"], 1)
        self.assertGreater(t.detail["periode_selain_mingguan"], 0)

    def test_token_salah_gagal_tanpa_membocorkan_token(self):
        alamat = self._server("token-benar")
        with override_settings(DHIS2_URL=alamat, DHIS2_TOKEN="token-salah-rahasia", DHIS2_PEMETAAN=self._pemetaan(),
                               DHIS2_MINGGU_AWAL=2, DHIS2_ARSIP=False, DHIS2_IZINKAN_HTTP=False):
            t = KONEKTOR["dhis2"]().jalankan()
        self.assertEqual(t.status, "gagal")
        self.assertIn("401", " ".join(t.galat))
        self.assertNotIn("token-salah-rahasia", json.dumps([t.galat, t.detail]))
        self.assertEqual(DataManusia.objects.count(), 0)


    def test_jelajah_menampilkan_metadata_tanpa_token(self):
        from io import StringIO

        from django.core.management import call_command
        alamat = self._server("token-jelajah")
        with override_settings(DHIS2_URL=alamat, DHIS2_TOKEN="token-jelajah", DHIS2_IZINKAN_HTTP=False):
            keluar = StringIO()
            call_command("dhis2_jelajah", stdout=keluar)
            rinci = StringIO()
            call_command("dhis2_jelajah", "--set", "DS_MINGGUAN", stdout=rinci)
            semua = StringIO()
            call_command("dhis2_jelajah", "--semua", stdout=semua)
        teks = keluar.getvalue()
        self.assertIn("OU_AKAR", teks)
        self.assertNotIn("OU_BDG", teks)                       # hanya tingkat atas
        self.assertIn("DS_MINGGUAN", teks)
        self.assertNotIn("DS_BULANAN", teks)                   # bukan mingguan disembunyikan
        self.assertIn("DS_BULANAN", semua.getvalue())
        self.assertIn("DE_ILI", rinci.getvalue())
        self.assertNotIn("token-jelajah", teks + rinci.getvalue())

    def test_jelajah_tanpa_konfigurasi_memberi_petunjuk(self):
        from django.core.management import CommandError, call_command
        with override_settings(DHIS2_URL="", DHIS2_TOKEN=""):
            with self.assertRaises(CommandError):
                call_command("dhis2_jelajah")
