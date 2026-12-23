"""Uji fitur hasil penggabungan versi laptop (A) + versi nasional (B). Tanpa jaringan."""
import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
from datetime import date, timedelta
from io import StringIO
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from . import triangulasi as T
from .konektor import KONEKTOR, chirps, nasa_power, pkh, skdr_pdf, who
from .konektor.dasar import GagalAmbil, Konektor, Pengambil, TidakAda
from .models import DataLingkungan, KejadianHewanBulanan, SelSkor, SeriKonteks, SumberData, TarikanData, Wilayah
from .sumber import pastikan_sumber
from .validasi import saring_konektor

FX = Path(__file__).parent / "fixtures_publik"
GEO = {"type": "Polygon", "coordinates": [[[106.0, -7.0], [107.0, -7.0], [107.0, -6.0], [106.0, -6.0], [106.0, -7.0]]]}
ADA_PDF = all(importlib.util.find_spec(m) for m in ("pdfplumber", "pypdfium2"))


class AliasPerintahTest(TestCase):
    def test_alias_ambil_data_publik_memetakan_ke_konektor_kanonik(self):
        from .management.commands.ambil_data_publik import PETA
        self.assertEqual(PETA["who"], ["who_fluid", "who_flunet"])
        self.assertEqual(PETA["pkh"], ["pkh_sitrep"])
        self.assertEqual(PETA["skdr"], ["skdr_pdf"])
        self.assertTrue(all(k in KONEKTOR for v in PETA.values() for k in v))

    def test_alias_menjalankan_konektor_dan_hitung_skor(self):
        pastikan_sumber()
        dipanggil = {}

        def palsu(daftar, sejak_per, **kw):
            dipanggil.update(daftar=daftar, sejak=sejak_per)
            return {k: TarikanData.objects.create(konektor=k, status="berhasil") for k in daftar}
        with mock.patch("surveilans.management.commands.ambil_data_publik.jalankan_konektor", side_effect=palsu):
            call_command("ambil_data_publik", "who", "nasa_power", "--sejak", "2023-01-01", stdout=StringIO())
        self.assertEqual(dipanggil["daftar"], ["who_fluid", "who_flunet", "nasa_power"])
        self.assertEqual(dipanggil["sejak"], {"nasa_power": (2022, 52)})   # 1 Jan 2023 = ISO 2022-W52; WHO penuh

    def test_alias_tanpa_argumen_berarti_semua(self):
        pastikan_sumber()
        with mock.patch("surveilans.management.commands.ambil_data_publik.jalankan_konektor",
                        side_effect=lambda d, s, **k: {x: TarikanData.objects.create(konektor=x, status="berhasil")
                                                       for x in d}) as m:
            call_command("ambil_data_publik", "--tanpa-skor", stdout=StringIO())
        self.assertEqual(set(m.call_args.args[0]), set(KONEKTOR))

    def test_kanonik_tarik_data_publik_masih_ada(self):
        from django.core.management import get_commands
        self.assertIn("tarik_data_publik", get_commands())
        self.assertIn("ambil_data_publik", get_commands())


class PeranDbTest(TestCase):
    @override_settings(DB_PERAN="nyata")
    def test_data_contoh_ditolak_di_db_nyata(self):
        with self.assertRaisesMessage(CommandError, "DATA NYATA"):
            call_command("buat_data_contoh", stdout=StringIO())
        self.assertFalse(Wilayah.objects.exists())

    @override_settings(DB_PERAN="sintetis")
    def test_tarik_publik_ditolak_di_db_sintetis(self):
        with self.assertRaises(CommandError):
            call_command("ambil_data_publik", "who", stdout=StringIO())
        with self.assertRaises(CommandError):
            call_command("tarik_data_publik", "--sumber", "who_fluid", stdout=StringIO())

    @override_settings(DB_PERAN="sintetis")
    def test_tombol_tarik_sekarang_ditolak_di_db_sintetis(self):
        from django.contrib.auth.models import Group, User
        from .peran import ADMIN_ANALIS
        u = User.objects.create_user("an", password="x-Uji-12345")
        u.groups.add(Group.objects.get_or_create(name=ADMIN_ANALIS)[0])
        pastikan_sumber()
        self.client.force_login(u)
        with mock.patch("subprocess.Popen") as popen:
            self.client.post("/sumber-publik/tarik/", {"konektor": "who_fluid"})
        self.assertFalse(popen.called)
        self.assertFalse(TarikanData.objects.exists())

    def test_tebak_peran_dari_nama_file(self):
        import config.settings as S
        with mock.patch.dict(S.DATABASES["default"], {"NAME": "C:/x/DATA_NYATA_publik.sqlite3"}), \
                mock.patch.dict("os.environ", {"DB_PERAN": ""}):
            self.assertEqual(S._tebak_peran_db(), "nyata")
        with mock.patch.dict(S.DATABASES["default"], {"NAME": "C:/x/DATA_CONTOH_SINTETIS_demo.sqlite3"}), \
                mock.patch.dict("os.environ", {"DB_PERAN": ""}):
            self.assertEqual(S._tebak_peran_db(), "sintetis")


class SiapkanDbTest(TestCase):
    def test_db_baru_memuat_514_wilayah_dan_akun_demo(self):
        call_command("siapkan_db", "--tanpa-tarik", stdout=StringIO())
        self.assertEqual(Wilayah.objects.count(), 514)
        from django.contrib.auth.models import User
        self.assertTrue(User.objects.filter(username="analis").exists())
        call_command("siapkan_db", "--tanpa-tarik", stdout=StringIO())   # idempoten
        self.assertEqual(Wilayah.objects.count(), 514)

    def test_db_versi_lama_diganti_nama_bukan_dihapus(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "DATA_NYATA_publik.sqlite3"
            con = sqlite3.connect(p)
            con.execute("CREATE TABLE django_migrations (id integer primary key, app text, name text, applied text)")
            con.execute("INSERT INTO django_migrations (app, name, applied) VALUES "
                        "('surveilans', '0003_data_publik_konektor', '2026-10-01')")
            con.commit()
            con.close()
            skrip = Path(settings.BASE_DIR) / "scripts" / "periksa_db_lama.py"
            subprocess.run([sys.executable, str(skrip), str(p)], check=True, capture_output=True)
            self.assertFalse(p.exists())
            self.assertEqual(len(list(Path(d).glob("DATA_NYATA_publik.versi-lama-*.sqlite3"))), 1)
            # DB versi baru (0003_data_publik) dibiarkan
            q = Path(d) / "baru.sqlite3"
            con = sqlite3.connect(q)
            con.execute("CREATE TABLE django_migrations (id integer primary key, app text, name text, applied text)")
            con.execute("INSERT INTO django_migrations (app, name, applied) VALUES ('surveilans', '0003_data_publik', 'x')")
            con.commit()
            con.close()
            subprocess.run([sys.executable, str(skrip), str(q)], check=True, capture_output=True)
            self.assertTrue(q.exists())

    def test_hitung_ulang_hanya_mode_yang_berdata(self):
        Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)
        pastikan_sumber()
        for m in range(30, 41):
            DataLingkungan.objects.create(wilayah_id="3201", tahun=2026, minggu=m, sumber_id="chirps", curah_hujan_mm=10)
        T.hitung_ulang_semua()
        self.assertEqual(set(SelSkor.objects.values_list("mode", flat=True)), {"publik"})


class JendelaPkhTest(TestCase):
    def test_aturan_kamis_setiap_minggu_tepat_satu_bulan(self):
        semua = [o for b in range(1, 13) for o in T.minggu_dalam_bulan(2026, b, "kamis")]
        self.assertEqual(len(semua), len(set(semua)))                 # tidak ada minggu ganda
        self.assertEqual(len(semua), date(2026, 12, 28).isocalendar()[1])   # 53 minggu ISO 2026
        # Okt 2026: 1 Okt = Kamis -> W40 milik Oktober; W44 (Kamis 29 Okt) juga
        okt = [date.fromordinal(o).isocalendar()[1] for o in T.minggu_dalam_bulan(2026, 10, "kamis")]
        self.assertEqual(okt, [40, 41, 42, 43, 44])

    def test_aturan_bawaan_beririsan(self):
        b = [date.fromordinal(o).isocalendar()[1] for o in T.minggu_dalam_bulan(2026, 3)]
        self.assertEqual(b, [9, 10, 11, 12, 13, 14])
        with override_settings(PKH_JENDELA="kamis"):
            self.assertEqual([date.fromordinal(o).isocalendar()[1] for o in T.minggu_dalam_bulan(2026, 3)],
                             [10, 11, 12, 13])


class KetahananKonektorTest(TestCase):
    def test_who_halaman_html_gagal_keras_bukan_kosong(self):
        with self.assertRaisesMessage(ValueError, "Format WHO FluMart berubah"):
            who.parse_fluid(b"<html><body>Service unavailable</body></html>")
        with self.assertRaises(ValueError):
            who.parse_flunet(b"ISO_YEAR,ISO_WEEK\n2026,40\n")

    def test_dependensi_opsional_hilang_status_gagal_jelas(self):
        pastikan_sumber()

        class Palsu(Konektor):
            kode = "who_fluid"
            sumber_data = "who_fluid"
            butuh = ("modul_yang_tidak_ada_xyz",)

            def tarik(self, ambil):
                raise AssertionError("tidak boleh dipanggil")
        t = Palsu().jalankan()
        self.assertEqual(t.status, "gagal")
        self.assertIn("requirements-konektor.txt", " ".join(t.galat))

    def test_galat_server_selain_404_tidak_disembunyikan(self):
        with override_settings(KONEKTOR_JEDA_DETIK=0):
            p = Pengambil("uji", simpan_arsip=False)
            with mock.patch.object(p.sesi, "get", return_value=mock.Mock(status_code=403, content=b"", headers={})), \
                    mock.patch("time.sleep"):
                with self.assertRaises(GagalAmbil) as cm:
                    p.ambil("https://contoh.invalid/a")
            self.assertNotIsInstance(cm.exception, TidakAda)
            self.assertIn("403", str(cm.exception))
            with mock.patch.object(p.sesi, "get", return_value=mock.Mock(status_code=404, content=b"", headers={})):
                with self.assertRaises(TidakAda):
                    p.ambil("https://contoh.invalid/b")

    def test_pkh_pemisah_ribuan(self):
        self.assertEqual(pkh._int("1.090"), 1090)
        self.assertEqual(pkh._int("12.345"), 12345)
        self.assertIsNone(pkh._int("-"))

    def test_who_idempoten(self):
        pastikan_sumber()
        isi = (FX / "who_fid_IDN_sampel.csv").read_bytes()
        with mock.patch.object(Pengambil, "ambil", return_value=(isi, None)):
            who.FluID().jalankan()
            n = SeriKonteks.objects.count()
            who.FluID().jalankan()
        self.assertEqual(SeriKonteks.objects.count(), n)
        self.assertGreater(n, 0)

    def test_user_agent_kurung_seimbang(self):
        ua = settings.KONEKTOR_USER_AGENT
        self.assertEqual(ua.count("("), ua.count(")"))
        self.assertIn("kontak: ", ua)


class ValidasiKonektorTest(TestCase):
    def setUp(self):
        pastikan_sumber()
        Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Jawa Barat", geojson=GEO)

    def test_aturan_sama_dengan_unggahan(self):
        s = SumberData.objects.get(pk="nasa_power")
        depan = date.today() + timedelta(days=14)
        t, m = depan.isocalendar()[:2]
        objek = [DataLingkungan(wilayah_id="3201", tahun=2026, minggu=30, sumber=s, suhu_rata_c=27.1),
                 DataLingkungan(wilayah_id="3201", tahun=2026, minggu=31, sumber=s, curah_hujan_mm=-3),
                 DataLingkungan(wilayah_id="3201", tahun=t, minggu=m, sumber=s, suhu_rata_c=27.0),
                 DataLingkungan(wilayah_id="3201", tahun=2026, minggu=32, sumber=s, suhu_rata_c=55.0)]
        ok, r = saring_konektor(objek)
        self.assertEqual(len(ok), 2)                  # negatif & masa depan ditolak; suhu 55 °C = peringatan
        self.assertEqual((r["ditolak"], r["peringatan"]), (2, 1))

    def test_konektor_menolak_baris_buruk_dan_mencatat(self):
        class Uji(Konektor):
            kode = "nasa_power"
            sumber_data = "nasa_power"

            def tarik(self, ambil):
                s = SumberData.objects.get(pk="nasa_power")
                o = self.validasi([DataLingkungan(wilayah_id="3201", tahun=2026, minggu=30, sumber=s, suhu_rata_c=27.0),
                                   DataLingkungan(wilayah_id="3201", tahun=2026, minggu=31, sumber=s,
                                                  curah_hujan_mm=-1.0)])
                DataLingkungan.objects.bulk_create(o)
                self.baris = len(o)
        t = Uji().jalankan()
        self.assertEqual(DataLingkungan.objects.count(), 1)
        self.assertEqual(t.detail["validasi"]["ditolak"], 1)

    def test_kejadian_hewan_dan_seri_konteks(self):
        s = SumberData.objects.get(pk="pkh_sitrep")
        ok, r = saring_konektor([KejadianHewanBulanan(sumber=s, wilayah_id="3201", tahun=2026, bulan=3, penyakit="hpai",
                                                      kasus=90),
                                 KejadianHewanBulanan(sumber=s, wilayah_id="3201", tahun=2099, bulan=1, penyakit="hpai")])
        self.assertEqual((len(ok), r["ditolak"]), (1, 1))
        f = SumberData.objects.get(pk="who_flunet")
        ok, r = saring_konektor([SeriKonteks(sumber=f, tingkat="nasional", kode="IDN", indikator="flu_positif",
                                             tahun=2026, minggu=40, nilai=200),
                                 SeriKonteks(sumber=f, tingkat="nasional", kode="IDN", indikator="flu_diperiksa",
                                             tahun=2026, minggu=40, nilai=150)])
        self.assertEqual(len(ok), 2)                  # data resmi WHO: positif > diperiksa hanya peringatan
        self.assertEqual(r["peringatan"], 1)


class NasaPowerGeositTest(TestCase):
    def _resp(self, sumber, hujan, mulai=date(2026, 9, 1), n=7):
        hari = [(mulai + timedelta(days=i)).strftime("%Y%m%d") for i in range(n)]
        return json.dumps({"header": {"sources": sumber}, "properties": {"parameter": {
            "T2M": {h: 27.0 for h in hari}, "RH2M": {h: 80.0 for h in hari},
            "PRECTOTCORR": {h: hujan for h in hari}}}}).encode()

    def test_hujan_dari_respons_geosit_dibuang_suhu_tetap(self):
        h = nasa_power.parse_power(self._resp(["MERRA2", "GEOSIT"], 324.72))
        self.assertTrue(all("PRECTOTCORR" not in v for v in h.values()))
        self.assertTrue(all(v["T2M"] == 27.0 for v in h.values()))
        h2 = nasa_power.parse_power(self._resp(["MERRA2"], 13.53))
        self.assertTrue(all(v["PRECTOTCORR"] == 13.53 for v in h2.values()))

    def test_pencarian_biner_hari_terakhir_merra2(self):
        aman = date(2026, 9, 20)
        dipanggil = []

        def minta(a, b):
            dipanggil.append(b)
            return json.dumps({"header": {"sources": ["MERRA2"] + (["GEOSIT"] if b > aman else [])},
                               "properties": {"parameter": {}}}).encode()
        self.assertEqual(nasa_power.batas_hujan_aman(minta, date(2026, 9, 1), date(2026, 10, 20)), aman)
        self.assertLess(len(dipanggil), 8)

    def test_mingguan_hujan_hanya_minggu_lengkap(self):
        h = nasa_power.parse_power(self._resp(["MERRA2"], 2.0, mulai=date(2026, 8, 31), n=9))
        mg = nasa_power.mingguan(h)
        self.assertEqual(mg[(2026, 36)]["hujan"], 14.0)


class SkdrTeksHalamanTest(TestCase):
    @skipUnless(ADA_PDF, "pdfplumber/pypdfium2 tidak terpasang")
    def test_pypdfium2_menemukan_halaman_provinsi(self):
        isi = (FX / "skdr_m41_2026_hal46-47.pdf").read_bytes()
        self.assertEqual(skdr_pdf.halaman_provinsi(skdr_pdf.teks_halaman(isi)), [0, 1])

    @skipUnless(ADA_PDF, "pdfplumber/pypdfium2 tidak terpasang")
    def test_pencari_cepat_kosong_tetap_terbaca(self):
        # Akar galat KeyError 'skdr_ili' (versi B di Windows): pdftotext tidak bisa membuka NamedTemporaryFile yang
        # masih terbuka -> teks kosong -> tidak ada halaman target. Kini ada cadangan pdfplumber.
        isi = (FX / "skdr_m41_2026_hal46-47.pdf").read_bytes()
        with mock.patch.object(skdr_pdf, "teks_halaman", return_value=["", ""]):
            per = {ind: n for ind, t, m, n in skdr_pdf.parse_pdf(isi)}
        self.assertEqual(per["skdr_ili"]["35"], 327085)


class BasemapTest(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        self.u = User.objects.create_user("v", password="x-Uji-12345")

    def test_bawaan_tanpa_kunci_bukan_tile_osm_dan_referrer_tidak_dibuang(self):
        self.assertNotIn("tile.openstreetmap.org", settings.BASEMAP_URL)
        self.client.force_login(self.u)
        r = self.client.get("/")
        self.assertContains(r, "basemap-data")
        self.assertContains(r, settings.BASEMAP_URL.split("{")[0])
        self.assertContains(r, "OpenStreetMap contributors")
        self.assertNotContains(r, "tile.openstreetmap.org")
        self.assertEqual(r.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin")

    def test_carto_dengan_kunci(self):
        import importlib
        import config.settings as S
        with mock.patch.dict("os.environ", {"CARTO_API_KEY": "abc123", "BASEMAP_URL": ""}):
            os_env = __import__("os").environ
            os_env.pop("BASEMAP_URL")
            importlib.reload(S)
            try:
                self.assertIn("rastertiles/light_all", S.BASEMAP_URL)
                self.assertIn("key=abc123", S.BASEMAP_URL)
                self.assertIn("CARTO", S.BASEMAP_ATTRIBUTION)
            finally:
                os_env.pop("CARTO_API_KEY")
                importlib.reload(S)
        self.assertNotIn("cartocdn", S.BASEMAP_URL)

    @override_settings(BASEMAP_AKTIF=False)
    def test_basemap_bisa_dimatikan(self):
        self.client.force_login(self.u)
        r = self.client.get("/")
        self.assertContains(r, '"url": ""')
