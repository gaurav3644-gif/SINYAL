"""Uji konektor OpenAQ (arsip S3 publik) PM2.5 untuk validasi. Tanpa jaringan: berkas harian dibuat di dalam uji dengan format
yang sama dengan arsip asli (kolom: location_id, sensors_id, location, datetime, lat, lon, parameter, units, value).
Jalankan: python manage.py test surveilans.test_openaq
"""
import gzip
import json
import random
import tempfile
import urllib.error
from datetime import date, datetime, timedelta, timezone
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from . import geotitik
from .konektor import KONEKTOR, openaq
from .konektor.dasar import GagalAmbil, Pengambil, TidakAda
from .management.commands import cari_stasiun_openaq as cari
from .models import DataManusia, StasiunUdara, SumberData, UdaraMingguan, Wilayah
from .sumber import pastikan_sumber

WIB = timezone(timedelta(hours=7))
UTC = timezone.utc


def kotak(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


def csv_gz(baris, header="location_id,sensors_id,location,datetime,lat,lon,parameter,units,value"):
    teks = header + "\n" + "\n".join(baris) + "\n"
    return gzip.compress(teks.encode("utf-8"))


def baris(dt_utc, nilai, parameter="pm25", satuan="µg/m³"):
    return f"99,1,Stasiun Uji,{dt_utc.isoformat()},-6.9,107.6,{parameter},{satuan},{nilai}"


def pengukuran_minggu(tahun, minggu, nilai_harian, jam_per_hari=24, mulai_jam=0):
    """[(datetime_utc, nilai)] untuk satu minggu ISO (WIB): nilai_harian = list 7 nilai (None = tanpa data hari itu)."""
    senin = date.fromisocalendar(tahun, minggu, 1)
    out = []
    for i, v in enumerate(nilai_harian):
        if v is None:
            continue
        for jam in range(mulai_jam, mulai_jam + jam_per_hari):
            out.append((datetime(senin.year, senin.month, senin.day, jam, 30, tzinfo=WIB).astimezone(UTC) + timedelta(days=i), v))
    return out


class UrlDanBacaTest(TestCase):
    def test_url_sesuai_tata_letak_arsip(self):
        self.assertEqual(openaq.url_hari("1066094", date(2026, 10, 5)),
                         "https://openaq-data-archive.s3.amazonaws.com/records/csv.gz/locationid=1066094/year=2026/month=10/"
                         "location-1066094-20261005.csv.gz")

    def test_baca_hari_menyaring_parameter_satuan_dan_nilai_rusak(self):
        d = datetime(2026, 10, 5, 3, 0, tzinfo=UTC)
        isi = csv_gz([
            baris(d, 40.5), baris(d, 55, "pm10"), baris(d, 30, "pm25", "ppm"), baris(d, -3), baris(d, 5000),
            baris(d, "abc"), "99,1,X,tanggal-rusak,-6,107,pm25,µg/m³,10", baris(d + timedelta(hours=1), 22),
            baris(d + timedelta(hours=2), 18, "pm25", "ug/m3")])
        hasil = openaq.baca_hari(isi)
        self.assertEqual([v for _, v in hasil], [40.5, 22.0, 18.0])
        self.assertTrue(all(dt.tzinfo is not None for dt, _ in hasil))

    def test_kolom_hilang_atau_gzip_rusak_gagal_keras(self):
        with self.assertRaises(ValueError):
            openaq.baca_hari(csv_gz(["1,2,3"], header="a,b,c"))
        with self.assertRaises(ValueError):
            openaq.baca_hari(b"bukan gzip")


class AgregatTest(TestCase):
    def test_minggu_penuh(self):
        a = openaq.agregat_mingguan(pengukuran_minggu(2026, 40, [10, 20, 30, 40, 50, 60, 70]))
        self.assertEqual(list(a), [(2026, 40)])
        self.assertAlmostEqual(a[(2026, 40)]["rerata"], 40.0)
        self.assertEqual((a[(2026, 40)]["maks"], a[(2026, 40)]["n_hari"], a[(2026, 40)]["n_jam"]), (70, 7, 168))

    def test_hari_lokal_wib_bukan_utc(self):
        # Minggu 40 WIB mulai Senin 00:00 WIB = Minggu 17:00 UTC. Jam 17:30 UTC Minggu termasuk SENIN WIB (minggu 40),
        # bukan minggu 39.
        data = pengukuran_minggu(2026, 40, [10] * 7)
        pertama = min(dt for dt, _ in data)
        self.assertEqual(pertama.astimezone(UTC).weekday(), 6)                 # Minggu UTC
        a = openaq.agregat_mingguan(data)
        self.assertEqual(set(a), {(2026, 40)})                                  # tidak bocor ke minggu 39
        self.assertEqual(a[(2026, 40)]["n_hari"], 7)

    def test_hari_butuh_minimal_18_jam(self):
        data = pengukuran_minggu(2026, 40, [10, 10, 10, 10, 10, 10, 10], jam_per_hari=17)
        self.assertEqual(openaq.agregat_mingguan(data), {})                    # semua hari hanya 17 jam
        data = pengukuran_minggu(2026, 40, [10] * 7, jam_per_hari=18)
        self.assertEqual(openaq.agregat_mingguan(data)[(2026, 40)]["n_hari"], 7)

    def test_minggu_butuh_minimal_5_hari_lengkap(self):
        self.assertEqual(openaq.agregat_mingguan(pengukuran_minggu(2026, 40, [10, 10, 10, 10, None, None, None])), {})
        a = openaq.agregat_mingguan(pengukuran_minggu(2026, 40, [10, 10, 10, 10, 10, None, None]))
        self.assertEqual(a[(2026, 40)]["n_hari"], 5)

    def test_pengukuran_subjam_dirata_per_jam(self):
        data = []
        senin = date.fromisocalendar(2026, 40, 1)
        for i in range(5):
            for jam in range(24):
                dasar = datetime(senin.year, senin.month, senin.day, jam, 0, tzinfo=WIB).astimezone(UTC) + timedelta(days=i)
                data += [(dasar + timedelta(minutes=5), 10), (dasar + timedelta(minutes=35), 30)]   # 2 bacaan per jam
        a = openaq.agregat_mingguan(data)[(2026, 40)]
        self.assertAlmostEqual(a["rerata"], 20.0)
        self.assertEqual(a["n_jam"], 120)                                      # jam, bukan bacaan

    def test_hanya_minggu_selesai_dikeluarkan(self):
        data = pengukuran_minggu(2026, 40, [10] * 7) + pengukuran_minggu(2026, 41, [10] * 7)
        self.assertEqual(set(openaq.agregat_mingguan(data, {(2026, 40)})), {(2026, 40)})

    def test_minggu_selesai(self):
        # Rabu 21 Okt 2026: minggu ISO 43 sedang berjalan; minggu 42 (12-18 Okt) adalah yang terakhir selesai
        self.assertEqual(openaq.minggu_selesai(date(2026, 10, 21), 3), [(2026, 40), (2026, 41), (2026, 42)])
        # Senin 19 Okt: minggu 42 baru saja selesai
        self.assertEqual(openaq.minggu_selesai(date(2026, 10, 19), 1), [(2026, 42)])
        # lintas tahun (W53 2026)
        self.assertEqual(openaq.minggu_selesai(date(2027, 1, 6), 2), [(2026, 52), (2026, 53)])


class GeoTitikTest(TestCase):
    def indeks(self):
        class W:
            def __init__(self, kode, geojson):
                self.kode, self.geojson = kode, geojson
        lubang = {"type": "Polygon", "coordinates": [kotak(0, 0, 10, 10)["coordinates"][0], kotak(4, 4, 6, 6)["coordinates"][0]]}
        multi = {"type": "MultiPolygon", "coordinates": [kotak(20, 0, 22, 2)["coordinates"], kotak(30, 0, 32, 2)["coordinates"]]}
        return geotitik.bangun_indeks([W("A", lubang), W("B", multi), W("C", {"type": "Point"})])

    def test_titik_dalam_dan_di_lubang(self):
        i = self.indeks()
        self.assertEqual(geotitik.kode_wilayah(2, 2, i), "A")
        self.assertIsNone(geotitik.kode_wilayah(5, 5, i))          # di dalam lubang
        self.assertIsNone(geotitik.kode_wilayah(50, 50, i))        # di luar semua

    def test_multipoligon_dan_urutan_lintang_bujur(self):
        i = self.indeks()
        self.assertEqual(geotitik.kode_wilayah(1, 31, i), "B")     # lat=1, lon=31 (BUKAN dibalik)
        self.assertIsNone(geotitik.kode_wilayah(31, 1, i))

    def test_geometri_tak_didukung_dilewati(self):
        self.assertEqual(len(self.indeks()), 2)


class KonektorOpenAQTest(TestCase):
    HARI_INI = date(2026, 10, 21)       # minggu 42 = minggu selesai terakhir

    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        cls.w = Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat",
                                       geojson=kotak(107.4, -7.1, 107.8, -6.8))
        cls.st = StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="99", nama="Stasiun Uji", lat=-6.9, lon=107.6,
                                             wilayah=cls.w)

    def siapkan_berkas(self, minggu_nilai):
        """{url: bytes}: berkas harian UTC dari pengukuran semua minggu; hari UTC tanpa data -> tidak ada berkas (404)."""
        per_hari = {}
        for (t, m), nilai in minggu_nilai.items():
            for dt, v in pengukuran_minggu(t, m, nilai):
                per_hari.setdefault(dt.date(), []).append(baris(dt, v))
        return {openaq.url_hari("99", h): csv_gz(b) for h, b in per_hari.items()}

    def jalankan(self, berkas, **opsi):
        diminta = []

        def palsu(self_, url, **kw):
            diminta.append(url)
            if url in berkas:
                return berkas[url], None
            raise TidakAda(f"404 {url}")

        with mock.patch.object(Pengambil, "ambil", palsu), mock.patch.object(Pengambil, "_tunggu", lambda *a, **k: None):
            t = KONEKTOR["openaq_pm25"](opsi={"hari_ini": self.HARI_INI, **opsi}).jalankan()
        return t, diminta

    def test_menyimpan_minggu_selesai_saja(self):
        berkas = self.siapkan_berkas({(2026, 41): [20] * 7, (2026, 42): [30] * 7, (2026, 43): [99] * 7})
        t, _ = self.jalankan(berkas)
        self.assertIn(t.status, ("berhasil", "sebagian"))
        d = {(u.tahun, u.minggu): u for u in UdaraMingguan.objects.all()}
        self.assertEqual(set(d), {(2026, 41), (2026, 42)})                         # minggu 43 belum selesai
        self.assertEqual(d[(2026, 42)].rerata, 30.0)
        self.assertEqual(d[(2026, 42)].n_hari, 7)
        self.st.refresh_from_db()
        self.assertEqual(self.st.data_terakhir, date(2026, 10, 18))
        self.assertEqual(t.data_akhir, "2026-W42")

    def test_minggu_tanpa_cukup_hari_tidak_disimpan(self):
        berkas = self.siapkan_berkas({(2026, 41): [20, 20, 20, 20, None, None, None]})
        self.jalankan(berkas)
        self.assertEqual(UdaraMingguan.objects.count(), 0)

    def test_idempoten_dan_hanya_ambil_ulang_dua_minggu_terakhir(self):
        berkas = self.siapkan_berkas({(2026, 38): [10] * 7, (2026, 41): [20] * 7, (2026, 42): [30] * 7})
        self.jalankan(berkas)
        n = UdaraMingguan.objects.count()
        _, diminta = self.jalankan(berkas)
        self.assertEqual(UdaraMingguan.objects.count(), n)
        # minggu 38 sudah tersimpan dan bukan 2 minggu terakhir: tidak diminta ulang
        tanggal38 = date.fromisocalendar(2026, 38, 3)
        self.assertFalse(any(f"{tanggal38:%Y%m%d}.csv.gz" in u for u in diminta))
        self.assertTrue(any("20261014" in u for u in diminta))                    # minggu 42 diminta ulang

    def test_revisi_data_memperbarui_nilai(self):
        self.jalankan(self.siapkan_berkas({(2026, 42): [30] * 7}))
        self.jalankan(self.siapkan_berkas({(2026, 42): [50] * 7}))
        self.assertEqual(UdaraMingguan.objects.get(tahun=2026, minggu=42).rerata, 50.0)

    def test_paksa_mengambil_semua_minggu(self):
        berkas = self.siapkan_berkas({(2026, 38): [10] * 7})
        self.jalankan(berkas)
        _, diminta = self.jalankan(berkas, paksa=True)
        self.assertTrue(any("20261014" in u or "20260916" in u for u in diminta))
        self.assertTrue(any("20260916" in u for u in diminta))                    # minggu 38 ikut diminta lagi

    def test_sejak_membatasi_rentang(self):
        berkas = self.siapkan_berkas({(2026, 39): [10] * 7, (2026, 42): [30] * 7})
        t = KONEKTOR["openaq_pm25"]
        with mock.patch.object(Pengambil, "ambil", lambda s_, url, **kw: (berkas[url], None) if url in berkas else (_ for _ in ()).throw(TidakAda("404"))), \
                mock.patch.object(Pengambil, "_tunggu", lambda *a, **k: None):
            t(sejak=(2026, 41), opsi={"hari_ini": self.HARI_INI}).jalankan()
        self.assertEqual({(u.tahun, u.minggu) for u in UdaraMingguan.objects.all()}, {(2026, 42)})

    def test_tanpa_stasiun_memberi_peringatan_bukan_galat(self):
        StasiunUdara.objects.all().delete()
        t, diminta = self.jalankan({})
        self.assertEqual(diminta, [])
        self.assertTrue(any("cari_stasiun_openaq" in g for g in t.galat))

    def test_berkas_rusak_dilewati_stasiun_lain_tetap_jalan(self):
        StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="77", nama="Lain", lat=-6.2, lon=106.8)
        berkas = self.siapkan_berkas({(2026, 42): [30] * 7})
        berkas[openaq.url_hari("77", date(2026, 10, 14))] = b"bukan gzip"
        t, _ = self.jalankan(berkas)
        self.assertEqual(UdaraMingguan.objects.filter(stasiun=self.st).count(), 1)
        self.assertTrue(any("gzip" in g for g in t.galat))

    def test_stasiun_nonaktif_tidak_diambil(self):
        StasiunUdara.objects.update(aktif=False)
        _, diminta = self.jalankan(self.siapkan_berkas({(2026, 42): [30] * 7}))
        self.assertEqual(diminta, [])

    def test_tidak_memengaruhi_skor_atau_tabel_data_wilayah(self):
        self.jalankan(self.siapkan_berkas({(2026, 42): [30] * 7}))
        from .models import DataLingkungan, SelSkor
        self.assertEqual((DataLingkungan.objects.count(), SelSkor.objects.count()), (0, 0))


class CariStasiunTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Jawa Barat",
                               geojson=kotak(107.4, -7.1, 107.8, -6.8))

    def jalankan(self, *args, **kw):
        out = StringIO()
        call_command("cari_stasiun_openaq", *args, stdout=out, **kw)
        return out.getvalue()

    def berkas(self, isi):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(isi, f)
        f.close()
        self.addCleanup(lambda: Path(f.name).unlink(missing_ok=True))
        return f.name

    def test_dari_berkas_memetakan_ke_kabkota(self):
        teks = self.jalankan("--dari-berkas", self.berkas([
            {"id": 123, "nama": "Dalam Bandung", "lat": -6.9, "lon": 107.6},
            {"id": 456, "nama": "Di laut", "lat": -9.0, "lon": 100.0}]))
        self.assertIn("2 stasiun diproses: 2 baru", teks)
        self.assertIn("1 di luar poligon", teks)
        self.assertEqual(StasiunUdara.objects.get(id_sumber="123").wilayah_id, "3273")
        self.assertIsNone(StasiunUdara.objects.get(id_sumber="456").wilayah_id)

    def test_dijalankan_ulang_memperbarui_bukan_menggandakan(self):
        f = self.berkas([{"id": 123, "nama": "A", "lat": -6.9, "lon": 107.6}])
        self.jalankan("--dari-berkas", f)
        teks = self.jalankan("--dari-berkas", f)
        self.assertIn("0 baru, 1 diperbarui", teks)
        self.assertEqual(StasiunUdara.objects.count(), 1)

    def test_tanpa_kunci_dan_berkas_memberi_petunjuk_pendaftaran(self):
        with self.assertRaises(CommandError) as e:
            self.jalankan(kunci="")
        self.assertIn("explore.openaq.org/register", str(e.exception))

    def test_respons_api_disaring_hanya_yang_punya_sensor_pm25(self):
        resp = {"results": [
            {"id": 1, "name": "Punya PM2.5", "coordinates": {"latitude": -6.9, "longitude": 107.6}, "provider": {"name": "AirNow"},
             "sensors": [{"parameter": {"name": "pm25"}}, {"parameter": {"name": "o3"}}]},
            {"id": 2, "name": "Hanya ozon", "coordinates": {"latitude": -6.9, "longitude": 107.6}, "sensors": [{"parameter": {"name": "o3"}}]},
            {"id": 3, "name": "Tanpa koordinat", "coordinates": {}, "sensors": [{"parameter": {"name": "pm25"}}]}]}
        diminta = []
        with mock.patch.object(cari, "minta", lambda url, kunci, timeout=60: diminta.append((url, kunci)) or resp):
            teks = self.jalankan(kunci="kunci-uji")
        self.assertIn("1 stasiun diproses", teks)
        self.assertEqual(StasiunUdara.objects.get().id_sumber, "1")
        self.assertEqual(StasiunUdara.objects.get().penyedia, "AirNow")
        self.assertIn("iso=ID", diminta[0][0])
        self.assertEqual(diminta[0][1], "kunci-uji")

    def test_kunci_ditolak_dilaporkan_jelas(self):
        def tolak(url, kunci, timeout=60):
            raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
        with mock.patch.object(cari, "minta", tolak):
            with self.assertRaises(CommandError) as e:
                self.jalankan(kunci="salah")
        self.assertIn("HTTP 401", str(e.exception))


class PerkiraanLagPm25Test(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Uji", geojson=kotak(107.4, -7.1, 107.8, -6.8))

    def test_menemukan_lag_pm25_ke_ili(self):
        st = StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="1", nama="A", lat=-6.9, lon=107.6, wilayah_id="3273")
        luar = StasiunUdara.objects.create(sumber_id="openaq_pm25", id_sumber="2", nama="Di laut", lat=-9, lon=100)
        rnd = random.Random(5)
        awal = date.fromisocalendar(2025, 1, 1)
        pm = [rnd.uniform(5, 200) for _ in range(70)]
        for i in range(70):
            t, m, _ = (awal + timedelta(weeks=i)).isocalendar()
            for s in (st, luar):
                UdaraMingguan.objects.create(stasiun=s, tahun=t, minggu=m, rerata=pm[i], maks=pm[i] * 1.5, n_hari=7, n_jam=168)
            if i >= 2:
                DataManusia.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="sentinel_pkm",
                                           jumlah_ili=int(20 + pm[i - 2] * 0.5))
        out = StringIO()
        call_command("perkiraan_lag", "--pendorong", "pm25", "--hasil", "ili", "--maks-lag", "5", "--min-minggu", "30", stdout=out)
        teks = out.getvalue()
        self.assertIn("PM2.5 (stasiun OpenAQ / model CAMS)", teks)
        self.assertIn("Lag dengan |r| terbesar: 2 minggu", teks)
        self.assertIn("Pasangan seri (wilayah x sumber): 1", teks)          # stasiun di luar kab/kota tidak dipakai
