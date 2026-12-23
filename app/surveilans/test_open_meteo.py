"""Uji konektor Open-Meteo (ERA5 + CAMS PM2.5) dan perbandingan sumber lingkungan. Tanpa jaringan: respons dibuat di dalam uji
dengan bentuk yang sama dengan API asli (satu lokasi = objek; banyak lokasi = list objek urut sesuai permintaan).
Jalankan: python manage.py test surveilans.test_open_meteo
"""
import json
from datetime import date, datetime, timedelta, timezone
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings

from . import perbandingan as P
from . import triangulasi
from .konektor import KONEKTOR, SUMBER_PUBLIK, open_meteo as om
from .konektor.dasar import GagalAmbil, Pengambil
from .models import DataLingkungan, StasiunUdara, TarikanData, UdaraMingguan, Wilayah
from .sumber import pastikan_sumber

WIB = timezone(timedelta(hours=7))
HARI_INI = date(2026, 10, 21)       # Rabu; minggu 42 (12-18 Okt) selesai, minggu 43 belum


def kotak(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y0]]]}


def blok_harian(mulai, akhir, suhu=27.0, rh=80.0, hujan=2.0, kosong_setelah=None):
    """Objek `daily` seperti respons archive-api; hari > kosong_setelah bernilai null (ERA5T belum ada)."""
    hari, d = [], mulai
    while d <= akhir:
        hari.append(d)
        d += timedelta(days=1)
    def seri(v):
        return [None if kosong_setelah and h > kosong_setelah else v for h in hari]
    return {"latitude": -6.75, "longitude": 107.5, "daily": {
        "time": [h.isoformat() for h in hari], "temperature_2m_mean": seri(suhu),
        "relative_humidity_2m_mean": seri(rh), "precipitation_sum": seri(hujan)}}


def blok_jam(mulai, akhir, nilai=30.0):
    """Objek `hourly` (waktu WIB tanpa zona) seperti respons air-quality-api."""
    jam, d = [], datetime(mulai.year, mulai.month, mulai.day)
    ujung = datetime(akhir.year, akhir.month, akhir.day, 23)
    while d <= ujung:
        jam.append(d.strftime("%Y-%m-%dT%H:%M"))
        d += timedelta(hours=1)
    return {"latitude": -6.8, "longitude": 107.6, "hourly": {"time": jam, "pm2_5": [nilai] * len(jam)}}


class ParseTest(TestCase):
    def test_baca_daftar_satu_lokasi_dan_banyak(self):
        self.assertEqual(len(om.baca_daftar(json.dumps({"daily": {}}))), 1)
        self.assertEqual(len(om.baca_daftar(json.dumps([{"daily": {}}, {"daily": {}}]))), 2)

    def test_galat_api_menjadi_gagal_ambil(self):
        with self.assertRaises(GagalAmbil) as c:
            om.baca_daftar(json.dumps({"error": True, "reason": "Daily API request limit exceeded"}))
        self.assertIn("limit", str(c.exception))
        with self.assertRaises(GagalAmbil):
            om.baca_daftar(json.dumps("bukan objek"))

    def test_mingguan_era5_hujan_hanya_bila_tujuh_hari(self):
        h = om.harian_era5(blok_harian(date(2026, 10, 5), date(2026, 10, 18), hujan=3.0))     # minggu 41 dan 42 lengkap
        mg = om.mingguan_era5(h)
        self.assertEqual(mg[(2026, 41)]["hujan"], 21.0)
        self.assertEqual(mg[(2026, 42)]["suhu"], 27.0)
        self.assertEqual(mg[(2026, 42)]["hari"], 7)

    def test_minggu_parsial_enam_hari_tanpa_hujan_empat_hari_dibuang(self):
        mg = om.mingguan_era5(om.harian_era5(blok_harian(date(2026, 10, 5), date(2026, 10, 10))))      # Sen-Sab = 6 hari
        self.assertIsNone(mg[(2026, 41)]["hujan"])
        self.assertEqual(mg[(2026, 41)]["hari"], 6)
        self.assertEqual(om.mingguan_era5(om.harian_era5(blok_harian(date(2026, 10, 5), date(2026, 10, 8)))), {})

    def test_nilai_null_dilewati(self):
        h = om.harian_era5(blok_harian(date(2026, 10, 5), date(2026, 10, 11), kosong_setelah=date(2026, 10, 9)))     # 5 hari berdata
        mg = om.mingguan_era5(h)
        self.assertEqual(mg[(2026, 41)]["hari"], 5)
        self.assertIsNone(mg[(2026, 41)]["hujan"])

    def test_pengukuran_cams_zona_wib_dan_batas(self):
        blok = {"hourly": {"time": ["2026-10-05T00:00", "2026-10-05T01:00", "2026-10-05T02:00", "2026-10-05T03:00"],
                           "pm2_5": [10.0, None, -1.0, 9000.0]}}
        p = om.pengukuran_cams(blok)
        self.assertEqual(p, [(datetime(2026, 10, 5, 0, tzinfo=WIB), 10.0)])        # null, negatif, dan > 5000 dibuang
        self.assertEqual(p[0][0].utcoffset(), timedelta(hours=7))

    def test_minggu_lengkap(self):
        self.assertEqual(om.minggu_lengkap(date(2026, 10, 5), date(2026, 10, 20)), {(2026, 41), (2026, 42)})
        self.assertEqual(om.minggu_lengkap(date(2026, 10, 7), date(2026, 10, 20)), {(2026, 42)})     # mulai di tengah minggu

    def test_perkiraan_biaya(self):
        self.assertEqual(om.perkiraan_biaya(10, 14, 3), 10)
        self.assertEqual(om.perkiraan_biaya(10, 28, 3), 20)
        self.assertEqual(om.perkiraan_biaya(1, 3, 1), 1)      # minimal 1 per lokasi


class DasarKonektor(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        # A dan B satu sel ERA5 (0,25°) dan satu sel CAMS (0,1°); C sel lain
        cls.a = Wilayah.objects.create(kode="3201", nama="Kab A", jenis="Kabupaten", provinsi="Jawa Barat", geojson=kotak(0, 0, 1, 1),
                                       titik_lat=-6.74, titik_lon=107.52)
        cls.b = Wilayah.objects.create(kode="3202", nama="Kab B", jenis="Kabupaten", provinsi="Jawa Barat", geojson=kotak(0, 0, 1, 1),
                                       titik_lat=-6.76, titik_lon=107.48)
        cls.c = Wilayah.objects.create(kode="3273", nama="Kota C", jenis="Kota", provinsi="Jawa Barat", geojson=kotak(0, 0, 1, 1),
                                       titik_lat=-6.90, titik_lon=107.61)

    def jalankan(self, kode, respons, sejak=None, **opsi):
        """respons(params) -> objek/list yang dijadikan JSON. Kembalikan (TarikanData, [params])."""
        diminta = []

        def palsu(self_, url, params=None, **kw):
            diminta.append((url, params))
            r = respons(url, params)
            if isinstance(r, Exception):
                raise r
            return (r if isinstance(r, bytes) else json.dumps(r).encode()), None

        self.tidur, jam = [], [1000.0]

        def tidur(detik):
            self.tidur.append(detik)
            jam[0] += detik                      # jam palsu maju sebanyak tidur, seperti waktu sungguhan

        with mock.patch.object(om.time, "monotonic", lambda: jam[0]), mock.patch.object(Pengambil, "ambil", palsu), mock.patch.object(Pengambil, "_tunggu", lambda *a, **k: None), \
                mock.patch.object(om._OpenMeteo, "_tidur", staticmethod(tidur)):
            t = KONEKTOR[kode](sejak=sejak, opsi={"hari_ini": HARI_INI, **opsi}).jalankan()
        return t, diminta


@override_settings(OPEN_METEO_AWAL="2026-10-05", OPEN_METEO_LOKASI=20, KONEKTOR_PROVINSI=[])
class KonektorEra5Test(DasarKonektor):
    def respons(self, **kw):
        def f(url, params):
            n = len(params["latitude"].split(","))
            blok = blok_harian(date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"]), **kw)
            return [blok] * n if n > 1 else blok
        return f

    def test_menyimpan_per_wilayah_dan_menggabung_sel_grid(self):
        t, diminta = self.jalankan("open_meteo_era5", self.respons())
        self.assertEqual(t.status, "berhasil", t.galat)
        self.assertEqual(len(diminta), 1)                                         # 3 kab, 2 sel grid -> satu permintaan, dua lokasi
        url, params = diminta[0]
        self.assertEqual(url, om.URL_ERA5)
        self.assertEqual(len(params["latitude"].split(",")), 2)
        self.assertEqual(params["models"], "era5")
        self.assertEqual(params["timezone"], "Asia/Jakarta")
        self.assertEqual(params["end_date"], "2026-10-20")                        # kemarin, bukan hari ini
        d = {(r.wilayah_id, r.tahun, r.minggu): r for r in DataLingkungan.objects.filter(sumber_id="open_meteo_era5")}
        self.assertEqual({k[0] for k in d}, {"3201", "3202", "3273"})
        self.assertEqual(d[("3201", 2026, 42)].curah_hujan_mm, 14.0)             # 7 x 2,0 mm
        self.assertEqual(d[("3202", 2026, 42)].suhu_rata_c, 27.0)
        self.assertEqual(d[("3273", 2026, 42)].kelembapan_rh, 80.0)
        self.assertFalse(any(r.is_sintetis for r in d.values()))
        self.assertEqual(t.detail["kelompok_selesai"], 1)

    def test_minggu_berjalan_tidak_lengkap_tidak_diisi_hujan(self):
        self.jalankan("open_meteo_era5", self.respons())
        # 19-20 Okt: baru 2 hari berdata -> minggu 43 tidak disimpan sama sekali
        self.assertFalse(DataLingkungan.objects.filter(sumber_id="open_meteo_era5", tahun=2026, minggu=43).exists())

    def test_hari_era5t_belum_ada_membuat_minggu_tak_lengkap(self):
        self.jalankan("open_meteo_era5", self.respons(kosong_setelah=date(2026, 10, 14)))      # minggu 42 hanya 3 hari berdata
        self.assertFalse(DataLingkungan.objects.filter(sumber_id="open_meteo_era5", tahun=2026, minggu=42).exists())
        self.assertTrue(DataLingkungan.objects.filter(sumber_id="open_meteo_era5", tahun=2026, minggu=41).exists())

    def test_inkremental_melanjutkan_dari_minggu_terakhir_dikurangi_tumpang_tindih(self):
        self.jalankan("open_meteo_era5", self.respons())
        _, diminta = self.jalankan("open_meteo_era5", self.respons())
        mulai = {p["start_date"] for _, p in diminta}
        # minggu terakhir tersimpan = 43 (Senin 19 Okt); mundur 14 hari = 5 Okt (juga awal) -> tidak melebihi awal
        self.assertEqual(mulai, {"2026-10-05"})

    def test_sejak_memaksa_awal_baru(self):
        self.jalankan("open_meteo_era5", self.respons())
        _, diminta = self.jalankan("open_meteo_era5", self.respons(), sejak=(2026, 42))
        self.assertEqual({p["start_date"] for _, p in diminta}, {"2026-10-12"})

    def test_upsert_tidak_menggandakan_dan_memperbarui_revisi(self):
        self.jalankan("open_meteo_era5", self.respons(suhu=27.0))
        n = DataLingkungan.objects.filter(sumber_id="open_meteo_era5").count()
        self.jalankan("open_meteo_era5", self.respons(suhu=28.0))
        self.assertEqual(DataLingkungan.objects.filter(sumber_id="open_meteo_era5").count(), n)
        self.assertEqual(DataLingkungan.objects.get(wilayah_id="3201", tahun=2026, minggu=42).suhu_rata_c, 28.0)

    def test_anggaran_harian_menghentikan_dan_dapat_dilanjutkan(self):
        t, diminta = self.jalankan("open_meteo_era5", self.respons(), batas=1)
        self.assertEqual(diminta, [])
        self.assertEqual(t.status, "sebagian")
        self.assertEqual(t.detail["kelompok_dilewati"], 1)
        self.assertTrue(any("Anggaran harian" in g for g in t.galat))
        self.assertEqual(DataLingkungan.objects.filter(sumber_id="open_meteo_era5").count(), 0)

    def test_anggaran_memperhitungkan_tarikan_hari_ini(self):
        TarikanData.objects.create(konektor="open_meteo_cams", pemicu="uji", detail={"biaya_perkiraan": 7999})
        t, diminta = self.jalankan("open_meteo_era5", self.respons())
        self.assertEqual(diminta, [])                                              # sisa anggaran < biaya permintaan
        self.assertEqual(t.status, "sebagian")

    def test_batas_429_menunggu_sekali_lalu_berhenti(self):
        t, diminta = self.jalankan("open_meteo_era5", lambda u, p: GagalAmbil("HTTP 429 setelah 3 percobaan"))
        self.assertEqual(len(diminta), 2)                        # percobaan awal + satu percobaan ulang setelah menunggu
        self.assertEqual(self.tidur, [150.0])
        self.assertEqual(t.status, "sebagian")
        self.assertEqual(t.detail["kelompok_dilewati"], 1)

    def test_429_sekali_lalu_pulih_melanjutkan(self):
        normal = self.respons()
        n = []

        def f(u, p):
            n.append(1)
            return GagalAmbil("HTTP 429") if len(n) == 1 else normal(u, p)
        t, diminta = self.jalankan("open_meteo_era5", f)
        self.assertEqual(t.status, "berhasil", t.galat)
        self.assertEqual(len(diminta), 2)
        self.assertEqual(t.detail["jeda_429"], 1)
        self.assertEqual(DataLingkungan.objects.filter(sumber_id="open_meteo_era5").values("wilayah_id").distinct().count(), 3)

    @override_settings(OPEN_METEO_BATAS_JAM=2, OPEN_METEO_LOKASI=1)
    def test_laju_per_jam_membuat_menunggu(self):
        t, diminta = self.jalankan("open_meteo_era5", self.respons())
        self.assertEqual(len(diminta), 2)
        self.assertEqual(len(self.tidur), 1)                      # permintaan kedua menunggu jendela satu jam
        self.assertGreater(self.tidur[0], 3000)
        self.assertGreater(t.detail["detik_menunggu"], 3000)

    def test_galat_json_api_dilaporkan(self):
        t, _ = self.jalankan("open_meteo_era5", lambda u, p: {"error": True, "reason": "Parameter salah"})
        self.assertEqual(t.status, "sebagian")
        self.assertTrue(any("Parameter salah" in g for g in t.galat))

    def test_respons_terpotong_dibagi_dua_dan_diulang(self):
        normal = self.respons()

        def f(url, params):
            if len(params["latitude"].split(",")) > 1:
                return b'[{"latitude":-6.75,"daily":{"time":["2026-10-05"]}}Unexpected error while streaming data: timeoutReached'
            return normal(url, params)
        t, diminta = self.jalankan("open_meteo_era5", f)
        self.assertEqual(len(diminta), 3)                       # 1 permintaan 2 lokasi (terpotong) + 2 permintaan 1 lokasi
        self.assertEqual(t.detail["kelompok_dibagi"], 1)
        self.assertEqual(DataLingkungan.objects.filter(sumber_id="open_meteo_era5").values("wilayah_id").distinct().count(), 3)

    def test_lokasi_tunggal_terpotong_dilaporkan_tanpa_menghentikan_yang_lain(self):
        normal = self.respons()

        def f(url, params):
            if params["latitude"].startswith("-6.9000"):          # sel Kota C saja yang terpotong
                return b'{"daily": Unexpected error while streaming data: timeoutReached'
            return normal(url, params)
        with override_settings(OPEN_METEO_LOKASI=1):
            t, _ = self.jalankan("open_meteo_era5", f)
        self.assertEqual(t.status, "sebagian")
        self.assertTrue(any("bukan JSON utuh" in g for g in t.galat))
        self.assertEqual(set(DataLingkungan.objects.values_list("wilayah_id", flat=True)), {"3201", "3202"})

    def test_jumlah_lokasi_tidak_cocok_ditolak(self):
        t, _ = self.jalankan("open_meteo_era5", lambda u, p: [blok_harian(date(2026, 10, 5), date(2026, 10, 18))])    # 2 diminta, 1 balik
        self.assertEqual(DataLingkungan.objects.filter(sumber_id="open_meteo_era5").count(), 0)
        self.assertTrue(any("mengembalikan 1 lokasi" in g for g in t.galat))

    def test_batas_lokasi_per_permintaan(self):
        with override_settings(OPEN_METEO_LOKASI=1):
            t, diminta = self.jalankan("open_meteo_era5", self.respons())
        self.assertEqual(len(diminta), 2)
        self.assertEqual(t.status, "berhasil", t.galat)

    @override_settings(KONEKTOR_PROVINSI=["99"])
    def test_filter_provinsi(self):
        t, diminta = self.jalankan("open_meteo_era5", self.respons())
        self.assertEqual(diminta, [])

    def test_opsi_wilayah(self):
        _, diminta = self.jalankan("open_meteo_era5", self.respons(), wilayah=["3273"])
        self.assertEqual(len(diminta[0][1]["latitude"].split(",")), 1)


@override_settings(OPEN_METEO_AWAL="2026-10-05", OPEN_METEO_LOKASI=20, KONEKTOR_PROVINSI=[])
class KonektorCamsTest(DasarKonektor):
    def respons(self, nilai=30.0):
        def f(url, params):
            n = len(params["latitude"].split(","))
            blok = blok_jam(date.fromisoformat(params["start_date"]), date.fromisoformat(params["end_date"]), nilai)
            return [blok] * n if n > 1 else blok
        return f

    def test_stasiun_virtual_dan_minggu_selesai(self):
        t, diminta = self.jalankan("open_meteo_cams", self.respons())
        self.assertEqual(t.status, "berhasil", t.galat)
        url, params = diminta[0]
        self.assertEqual((url, params["hourly"], params["domains"]), (om.URL_CAMS, "pm2_5", "cams_global"))
        self.assertEqual(StasiunUdara.objects.filter(sumber_id="open_meteo_cams").count(), 3)
        st = StasiunUdara.objects.get(sumber_id="open_meteo_cams", id_sumber="3273")
        self.assertEqual(st.wilayah_id, "3273")
        d = {(u.tahun, u.minggu): u for u in UdaraMingguan.objects.filter(stasiun=st)}
        self.assertEqual(set(d), {(2026, 41), (2026, 42)})                        # minggu 43 belum selesai
        self.assertEqual((d[(2026, 42)].rerata, d[(2026, 42)].maks, d[(2026, 42)].n_hari, d[(2026, 42)].n_jam), (30.0, 30.0, 7, 168))
        self.assertEqual(st.data_terakhir, date(2026, 10, 18))

    def test_tidak_meminta_hari_ini_atau_prakiraan(self):
        _, diminta = self.jalankan("open_meteo_cams", self.respons())
        self.assertEqual(diminta[0][1]["end_date"], "2026-10-20")
        self.assertNotIn("forecast_days", diminta[0][1])

    def test_tidak_mengisi_data_ke_dataset_lingkungan_dan_tidak_menyentuh_openaq(self):
        self.jalankan("open_meteo_cams", self.respons())
        self.assertEqual(DataLingkungan.objects.count(), 0)
        self.assertEqual(UdaraMingguan.objects.exclude(stasiun__sumber_id="open_meteo_cams").count(), 0)

    def test_inkremental_dan_upsert(self):
        self.jalankan("open_meteo_cams", self.respons(30.0))
        n = UdaraMingguan.objects.count()
        _, diminta = self.jalankan("open_meteo_cams", self.respons(50.0))
        self.assertEqual(UdaraMingguan.objects.count(), n)
        self.assertEqual({p["start_date"] for _, p in diminta}, {"2026-10-05"})
        self.assertEqual(UdaraMingguan.objects.get(stasiun__id_sumber="3201", tahun=2026, minggu=42).rerata, 50.0)

    def test_data_jam_kurang_tidak_membuat_minggu(self):
        def f(url, params):
            blok = blok_jam(date(2026, 10, 5), date(2026, 10, 18))
            h = blok["hourly"]
            h["pm2_5"] = [v if (i % 24) < 10 else None for i, v in enumerate(h["pm2_5"])]       # hanya 10 jam/hari -> bukan hari lengkap
            n = len(params["latitude"].split(","))
            return [blok] * n if n > 1 else blok
        self.jalankan("open_meteo_cams", f)
        self.assertEqual(UdaraMingguan.objects.count(), 0)

    def test_anggaran(self):
        t, diminta = self.jalankan("open_meteo_cams", self.respons(), batas=1)
        self.assertEqual(diminta, [])
        self.assertEqual(t.status, "sebagian")


class RegistrasiDanSkorTest(DasarKonektor):
    def test_terdaftar(self):
        for k in ("open_meteo_era5", "open_meteo_cams"):
            self.assertIn(k, KONEKTOR)
            self.assertIn(k, SUMBER_PUBLIK)
            self.assertEqual(SUMBER_PUBLIK[k]["lapisan"], "lingkungan")
            self.assertIn("CC BY 4.0", KONEKTOR[k].lisensi)

    def test_era5_tidak_ikut_skor_bawaan(self):
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=40, sumber_id="open_meteo_era5", suhu_rata_c=27, curah_hujan_mm=5)
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=40, sumber_id="nasa_power", suhu_rata_c=26)
        d = triangulasi._muat("publik")
        sumber = {k[0] for k in d["lingkungan"].get("3201", {})}
        self.assertEqual(sumber, {"nasa_power"})

    @override_settings(SUMBER_TANPA_SKOR=())
    def test_era5_ikut_skor_bila_pengaturan_dikosongkan(self):
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=40, sumber_id="open_meteo_era5", suhu_rata_c=27)
        d = triangulasi._muat("publik")
        self.assertIn("open_meteo_era5", {k[0] for k in d["lingkungan"].get("3201", {})})

    def test_pengaturan_bawaan(self):
        from django.conf import settings
        self.assertEqual(tuple(settings.SUMBER_TANPA_SKOR), ("open_meteo_era5",))


class PerbandinganTest(TestCase):
    def test_statistik_sempurna_dan_bias(self):
        pas = [("w1", x, x + 2) for x in range(1, 11)] + [("w2", x, x + 2) for x in range(5, 15)]
        s = P.statistik(pas)
        self.assertEqual((s["n"], s["n_wilayah"]), (20, 2))
        self.assertAlmostEqual(s["r"], 1.0)
        self.assertAlmostEqual(s["r_anomali"], 1.0)
        self.assertAlmostEqual(s["bias"], -2.0)
        self.assertAlmostEqual(s["mae"], 2.0)
        self.assertAlmostEqual(s["rmse"], 2.0)

    def test_r_anomali_membuang_beda_level_antar_wilayah(self):
        # tingkat nilai searah antar-wilayah, tetapi di dalam wilayah tidak berhubungan sama sekali
        pas = [("w1", 1, 5), ("w1", 2, 1), ("w1", 3, 4), ("w1", 4, 2), ("w2", 101, 105), ("w2", 102, 101), ("w2", 103, 104), ("w2", 104, 102)]
        s = P.statistik(pas)
        self.assertGreater(s["r"], 0.9)
        self.assertLess(abs(s["r_anomali"]), 0.5)

    def test_peringkat_kembar_dan_sedikit_data(self):
        self.assertEqual(P.peringkat([5, 5, 1]), [2.5, 2.5, 1.0])
        s = P.statistik([("w", 1, 1), ("w", 2, 2)])
        self.assertIsNone(s["r"])
        self.assertEqual(s["n"], 2)

    def test_konstan_tidak_membagi_nol(self):
        s = P.statistik([("w", 1, 1), ("w", 1, 2), ("w", 1, 3)])
        self.assertIsNone(s["r"])


class PerbandinganDbTest(DasarKonektor):
    def test_lingkungan_hanya_data_nyata_pada_irisan(self):
        for t, (e, n) in enumerate([(27, 26), (28, 27), (29, 28), (30, 29)], start=40):
            DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=t, sumber_id="open_meteo_era5", suhu_rata_c=e)
            DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=t, sumber_id="nasa_power", suhu_rata_c=n)
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=44, sumber_id="open_meteo_era5", suhu_rata_c=31)    # tanpa pasangan
        DataLingkungan.objects.create(wilayah=self.b, tahun=2026, minggu=40, sumber_id="nasa_power", suhu_rata_c=99, is_sintetis=True)
        h = {x["judul"]: x for x in P.jalankan()}["Suhu: ERA5 vs NASA POWER"]
        self.assertEqual(h["n"], 4)
        self.assertAlmostEqual(h["bias"], 1.0)
        self.assertEqual((h["n_a"], h["n_b"]), (5, 4))

    def test_filter_provinsi(self):
        DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=40, sumber_id="open_meteo_era5", suhu_rata_c=27)
        self.assertEqual(P.muat_lingkungan("open_meteo_era5", "suhu_rata_c", ["32"]), {("3201", 2026, 40): 27})
        self.assertEqual(P.muat_lingkungan("open_meteo_era5", "suhu_rata_c", ["62"]), {})

    def test_pm25_rata_rata_antar_stasiun_per_wilayah(self):
        s1 = StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="1", nama="S1", lat=-6.9, lon=107.6, wilayah=self.c)
        s2 = StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="2", nama="S2", lat=-6.9, lon=107.6, wilayah=self.c)
        cams = StasiunUdara.objects.create(sumber_id="open_meteo_cams", id_sumber="3273", nama="C", lat=-6.9, lon=107.6, wilayah=self.c)
        for m in (40, 41, 42):
            for s, v in ((s1, 20 + m), (s2, 40 + m)):
                UdaraMingguan.objects.create(stasiun=s, tahun=2026, minggu=m, rerata=v, maks=v, n_hari=7, n_jam=168)
            UdaraMingguan.objects.create(stasiun=cams, tahun=2026, minggu=m, rerata=36 + m, maks=60, n_hari=7, n_jam=168)
        self.assertEqual(P.muat_udara("openaq_pm25")[("3273", 2026, 40)], 70)          # rerata 60 dan 80
        h = {x["judul"]: x for x in P.jalankan()}["PM2.5: model CAMS vs stasiun OpenAQ"]
        self.assertEqual(h["n"], 3)
        self.assertAlmostEqual(h["bias"], 6.0)          # CAMS 36+m vs rerata OpenAQ 30+m

    def test_perintah_teks_dan_json(self):
        out = StringIO()
        call_command("bandingkan_lingkungan", stdout=out)
        self.assertIn("Tidak ada kab-minggu yang sama", out.getvalue())
        out = StringIO()
        call_command("bandingkan_lingkungan", "--json", stdout=out)
        self.assertEqual(len(json.loads(out.getvalue())), len(P.PERBANDINGAN))

    def test_perintah_memperingatkan_sampel_kecil(self):
        for t in range(40, 44):
            DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=t, sumber_id="open_meteo_era5", suhu_rata_c=27 + t)
            DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=t, sumber_id="nasa_power", suhu_rata_c=26 + t)
        out = StringIO()
        call_command("bandingkan_lingkungan", stdout=out)
        self.assertIn("Sampel kecil", out.getvalue())


class PerkiraanLagSumberTest(DasarKonektor):
    def test_filter_sumber_pada_pendorong(self):
        from .management.commands import perkiraan_lag as pl
        for t in range(1, 6):
            DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=t, sumber_id="open_meteo_era5", suhu_rata_c=27)
            DataLingkungan.objects.create(wilayah=self.a, tahun=2026, minggu=t, sumber_id="nasa_power", suhu_rata_c=26)
        self.assertEqual(len(pl.seri_pendorong("publik", "suhu_rata_c")["3201"]), 2)
        solo = pl.seri_pendorong("publik", "suhu_rata_c", "open_meteo_era5")["3201"]
        self.assertEqual(len(solo), 1)
        self.assertEqual(set(solo[0].values()), {27})
