"""Uji jendela lag pada skoring dan perkiraan lag (korelasi silang). Tanpa jaringan.
Jalankan: python manage.py test surveilans.test_lag
"""
import random
from datetime import date, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from . import lag as L
from . import triangulasi as T
from .models import DataHewan, DataLingkungan, DataManusia, Wilayah
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[106.0, -7.0], [107.0, -7.0], [107.0, -6.0], [106.0, -6.0], [106.0, -7.0]]]}


def o(t, m):
    return T.senin(t, m)


def deret_lag(lag, n=80, seed=1):
    """Pendorong acak; hasil[t] = f(pendorong[t - lag]) + derau kecil. -> (pendorong, hasil) berkunci ordinal Senin."""
    rnd = random.Random(seed)
    awal = o(2025, 1)
    x = {awal + 7 * i: rnd.gauss(0, 1) for i in range(n)}
    y = {awal + 7 * i: 100 + 25 * x[awal + 7 * (i - lag)] + rnd.gauss(0, 2) for i in range(lag, n)}
    return x, y


class KorelasiSilangTest(TestCase):
    def test_menemukan_lag_yang_ditanam(self):
        x, y = deret_lag(3)
        r = L.korelasi_silang(x, y, maks_lag=8)
        g = L.gabung_korelasi([r])
        self.assertEqual(L.lag_terbaik(g, "mutlak"), 3)
        self.assertGreater(r[3][0], 0.95)
        self.assertLess(abs(r[0][0]), 0.5)

    def test_selisih_tetap_menemukan_lag(self):
        x, y = deret_lag(2, seed=7)
        r = L.korelasi_silang(x, y, maks_lag=6, selisih=True)
        self.assertEqual(L.lag_terbaik(L.gabung_korelasi([r]), "mutlak"), 2)

    def test_minggu_tanpa_data_dilewati_bukan_nol(self):
        x, y = deret_lag(1, n=80)
        for kunci in list(y)[::5]:        # lubang tiap 5 minggu pada hasil
            y[kunci] = None
        r = L.korelasi_silang(x, y, maks_lag=3)
        self.assertEqual(L.lag_terbaik(L.gabung_korelasi([r]), "mutlak"), 1)
        self.assertLess(r[1][1], 79)      # n lebih kecil dari seri penuh

    def test_riwayat_terlalu_pendek_tidak_dilaporkan(self):
        x, y = deret_lag(2, n=20)
        self.assertEqual(L.korelasi_silang(x, y, maks_lag=4, min_minggu=30), {})
        self.assertTrue(L.korelasi_silang(x, y, maks_lag=4, min_minggu=10))

    def test_seri_konstan_tidak_error(self):
        awal = o(2025, 1)
        x = {awal + 7 * i: 5.0 for i in range(60)}
        y = {awal + 7 * i: 10 + i % 3 for i in range(60)}
        self.assertEqual(L.korelasi_silang(x, y, maks_lag=3), {})

    def test_gabung_berbobot_dan_tanda_negatif(self):
        a = {0: (0.8, 100), 1: (0.2, 100)}
        b = {0: (0.4, 20), 1: (-0.9, 20)}
        g = L.gabung_korelasi([a, b])
        self.assertTrue(0.4 < g[0]["r"] < 0.8)          # lebih dekat ke seri yang lebih panjang
        self.assertEqual(g[0]["seri"], 2)
        self.assertEqual(g[0]["n"], 120)
        self.assertLess(g[0]["ci"][0], g[0]["r"])
        self.assertGreater(g[0]["ci"][1], g[0]["r"])
        self.assertEqual(L.lag_terbaik(g, "positif"), 0)
        self.assertEqual(L.lag_terbaik({1: {"r": -0.7}, 2: {"r": 0.2}}, "negatif"), 1)
        self.assertIsNone(L.lag_terbaik({}))

    def test_seri_biner_hewan_hanya_minggu_melapor(self):
        s = L.seri_biner_hewan({10, 11}, {10, 12})
        self.assertEqual(s, {10: 1.0, 11: 1.0, 12: 0.0})


# ----------------------------------------------------------------------------- skoring
def data_lingkungan(seri):
    return {"nama": {"chirps_v3": "CHIRPS"}, "manusia": {}, "hewan_peristiwa": {}, "hewan_lapor": set(),
            "hewan_nasional": set(), "lingkungan": {"3201": {("chirps_v3", "curah_hujan_mm", False): seri}},
            "tag": lambda s: ""}


def seri_anomali():
    """Riwayat 2023-2025 bergoyang 50/60; 2026: anomali 80 pada W36, normal pada W37 dan W38."""
    seri = {}
    for y in (2023, 2024, 2025):
        for i, m in enumerate(range(33, 42)):
            seri[o(y, m)] = 50 + (i % 2) * 10
    seri[o(2026, 36)], seri[o(2026, 37)], seri[o(2026, 38)] = 80, 56, 56
    return seri


class LagSkoringTest(TestCase):
    def test_bawaan_sama_dengan_perilaku_semula(self):
        self.assertEqual(T.parameter_lag(), (0, 2, 2))

    def test_lingkungan_bawaan_hanya_minggu_yang_sama(self):
        h = T.hitung_sel("3201", o(2026, 38), [], data_lingkungan(seri_anomali()))
        self.assertFalse(h["lingkungan_aktif"])               # anomali W36 tidak dihitung di W38
        self.assertTrue(h["ada_data_lingkungan"])
        h36 = T.hitung_sel("3201", o(2026, 36), [], data_lingkungan(seri_anomali()))
        self.assertTrue(h36["lingkungan_aktif"])
        self.assertNotIn("minggu sebelumnya", h36["alasan"]["lingkungan"][0])

    @override_settings(LAG_LINGKUNGAN_MINGGU=2)
    def test_lag_lingkungan_2_menangkap_anomali_dua_minggu_sebelumnya(self):
        h = T.hitung_sel("3201", o(2026, 38), [], data_lingkungan(seri_anomali()))
        self.assertTrue(h["lingkungan_aktif"])
        self.assertIn("2 minggu sebelumnya", h["alasan"]["lingkungan"][0])

    @override_settings(LAG_LINGKUNGAN_MINGGU=1)
    def test_lag_lingkungan_1_belum_cukup_untuk_anomali_dua_minggu_lalu(self):
        h = T.hitung_sel("3201", o(2026, 38), [], data_lingkungan(seri_anomali()))
        self.assertFalse(h["lingkungan_aktif"])

    @override_settings(LAG_LINGKUNGAN_MINGGU=2)
    def test_lag_tidak_mengubah_sel_yang_anomalinya_pada_minggu_itu(self):
        h = T.hitung_sel("3201", o(2026, 36), [], data_lingkungan(seri_anomali()))
        self.assertTrue(h["lingkungan_aktif"])
        self.assertNotIn("minggu sebelumnya", h["alasan"]["lingkungan"][0])   # lag 0 dipakai bila tersedia

    def hewan(self, minggu_kejadian):
        return {"nama": {}, "manusia": {}, "lingkungan": {}, "hewan_lapor": set(), "hewan_nasional": set(),
                "hewan_peristiwa": {"3201": [(o(2026, minggu_kejadian), "unggas: 3 mati mendadak")]}, "tag": lambda s: ""}

    def test_hewan_bawaan_simetris_dua_minggu(self):
        self.assertTrue(T.hitung_sel("3201", o(2026, 38), [], self.hewan(40))["hewan_aktif"])   # +2 minggu
        self.assertTrue(T.hitung_sel("3201", o(2026, 38), [], self.hewan(36))["hewan_aktif"])   # -2 minggu
        self.assertFalse(T.hitung_sel("3201", o(2026, 38), [], self.hewan(41))["hewan_aktif"])  # +3 minggu
        self.assertFalse(T.hitung_sel("3201", o(2026, 38), [], self.hewan(34))["hewan_aktif"])  # -4 minggu

    @override_settings(JENDELA_HEWAN_SEBELUM=4, JENDELA_HEWAN_SESUDAH=0)
    def test_hewan_asimetris_mendahului_manusia(self):
        self.assertTrue(T.hitung_sel("3201", o(2026, 38), [], self.hewan(34))["hewan_aktif"])   # 4 minggu sebelum
        self.assertFalse(T.hitung_sel("3201", o(2026, 38), [], self.hewan(39))["hewan_aktif"])  # setelahnya tidak dihitung
        self.assertTrue(T.hitung_sel("3201", o(2026, 38), [], self.hewan(38))["hewan_aktif"])   # minggu yang sama

    @override_settings(JENDELA_HEWAN_SEBELUM=0, JENDELA_HEWAN_SESUDAH=0)
    def test_hewan_hanya_minggu_yang_sama(self):
        self.assertFalse(T.hitung_sel("3201", o(2026, 38), [], self.hewan(37))["hewan_aktif"])
        self.assertTrue(T.hitung_sel("3201", o(2026, 38), [], self.hewan(38))["hewan_aktif"])


# ----------------------------------------------------------------------------- perintah
class PerkiraanLagPerintahTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Uji", geojson=GEO)

    def isi(self, lag=2, n=70):
        rnd = random.Random(3)
        awal = date.fromisocalendar(2025, 1, 1)
        hujan = [rnd.uniform(0, 100) for _ in range(n)]
        for i in range(n):
            t, m, _ = (awal + timedelta(weeks=i)).isocalendar()
            DataLingkungan.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="chirps_v3",
                                          curah_hujan_mm=hujan[i])
            if i >= lag:
                DataManusia.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="sentinel_pkm",
                                           jumlah_ili=int(20 + hujan[i - lag] * 2))

    def jalankan(self, *args):
        out = StringIO()
        call_command("perkiraan_lag", *args, stdout=out)
        return out.getvalue()

    def test_menemukan_lag_pada_data_di_basis_data(self):
        self.isi(lag=2)
        teks = self.jalankan("--pendorong", "curah_hujan_mm", "--hasil", "ili", "--maks-lag", "5", "--min-minggu", "30")
        self.assertIn("Lag dengan |r| terbesar: 2 minggu", teks)
        self.assertIn("Pasangan seri (wilayah x sumber): 1", teks)
        self.assertIn("LAG_LINGKUNGAN_MINGGU = 0", teks)

    def test_korelasi_lemah_diberi_peringatan_bukan_rekomendasi(self):
        rnd = random.Random(11)
        awal = date.fromisocalendar(2025, 1, 1)
        for i in range(70):
            t, m, _ = (awal + timedelta(weeks=i)).isocalendar()
            DataLingkungan.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="chirps_v3",
                                          curah_hujan_mm=rnd.uniform(0, 100))
            DataManusia.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="sentinel_pkm",
                                       jumlah_ili=rnd.randint(10, 40))     # tidak berhubungan sama sekali
        teks = self.jalankan("--maks-lag", "5", "--min-minggu", "30")
        self.assertIn("LEMAH", teks)
        self.assertIn("Pertahankan pengaturan bawaan", teks)

    def test_korelasi_kuat_tidak_diberi_peringatan_lemah(self):
        self.isi(lag=2)
        self.assertNotIn("LEMAH", self.jalankan("--maks-lag", "5", "--min-minggu", "30"))

    def test_tanpa_data_memberi_peringatan_bukan_galat(self):
        teks = self.jalankan("--pendorong", "suhu_rata_c", "--hasil", "sari")
        self.assertIn("Tidak ada pasangan seri", teks)

    def test_data_sintetis_tidak_ikut_mode_publik(self):
        self.isi(lag=2)
        DataManusia.objects.update(is_sintetis=True)
        teks = self.jalankan("--maks-lag", "4", "--min-minggu", "30")
        self.assertIn("Tidak ada pasangan seri", teks)

    def test_hewan_memakai_data_mingguan_saja(self):
        awal = date.fromisocalendar(2025, 1, 1)
        for i in range(60):
            t, m, _ = (awal + timedelta(weeks=i)).isocalendar()
            DataHewan.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="isikhnas", spesies="unggas",
                                     jumlah_mati_mendadak=(3 if i % 7 == 0 else 0))
            if i >= 2:
                DataManusia.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="sentinel_pkm",
                                           jumlah_ili=(40 if (i - 2) % 7 == 0 else 10))
        teks = self.jalankan("--pendorong", "hewan", "--hasil", "ili", "--maks-lag", "5", "--min-minggu", "30")
        self.assertIn("Lag dengan |r| terbesar: 2 minggu", teks)
        self.assertIn("JENDELA_HEWAN_SEBELUM = 2", teks)
