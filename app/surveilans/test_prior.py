"""Uji prior musiman nasional (WHO FluID) untuk baseline manusia. Tanpa jaringan.
Jalankan: python manage.py test surveilans.test_prior
"""
import math
import random
from datetime import date
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings

from . import prior as P
from . import triangulasi as T
from .models import DataManusia, SeriKonteks, SumberData, Wilayah
from .sumber import pastikan_sumber

GEO = {"type": "Polygon", "coordinates": [[[106.0, -7.0], [107.0, -7.0], [107.0, -6.0], [106.0, -6.0], [106.0, -7.0]]]}


def o(t, m):
    return T.senin(t, m)


def seri_musiman(tahun_awal=2014, tahun_akhir=2025, amplitudo=0.5, derau=0.0, seed=1, basis=0.02):
    """Seri nasional dengan musim sinus yang STABIL antar tahun: laju = basis * (1 + A sin(2 pi w / 52)) * (1 + derau)."""
    rnd = random.Random(seed)
    s = {}
    for y in range(tahun_awal, tahun_akhir + 1):
        for w in range(1, 53):
            n = 1 + (rnd.gauss(0, derau) if derau else 0)
            s[o(y, w)] = basis * (1 + amplitudo * math.sin(2 * math.pi * w / 52)) * max(n, 0.05)
    return s


def seri_derau(tahun_awal=2014, tahun_akhir=2025, seed=2):
    rnd = random.Random(seed)
    return {o(y, w): 0.02 * max(1 + rnd.gauss(0, 0.35), 0.05) for y in range(tahun_awal, tahun_akhir + 1) for w in range(1, 53)}


class RasioPriorTest(TestCase):
    def test_rasio_minggu_memakai_rata_rata_empat_minggu_sebelumnya(self):
        s = {o(2026, 10): 10, o(2026, 11): 10, o(2026, 12): 10, o(2026, 13): 10, o(2026, 14): 30}
        self.assertAlmostEqual(P.rasio_minggu(s, o(2026, 14)), 3.0)
        self.assertIsNone(P.rasio_minggu({o(2026, 14): 30, o(2026, 13): 10}, o(2026, 14)))      # < 3 dari 4 minggu
        self.assertIsNone(P.rasio_minggu({o(2026, k): 0 for k in range(10, 14)} | {o(2026, 14): 5}, o(2026, 14)))  # rata-rata 0

    def test_prior_mengenali_musim_yang_stabil(self):
        s = seri_musiman()
        # minggu 10 -> 14 pada sinus: R = f(14) / mean(f(10..13)); harus > 1 (musim naik) dan = nilai teoretis
        f = lambda w: 1 + 0.5 * math.sin(2 * math.pi * w / 52)
        harapan = f(14) / (sum(f(w) for w in (10, 11, 12, 13)) / 4)
        r, n = P.rasio_prior(s, o(2026, 14))
        self.assertAlmostEqual(r, harapan, places=3)
        self.assertGreater(r, 1)
        self.assertEqual(n, 10)                              # 2014-2025 tanpa 2020 dan 2021

    def test_tahun_terdistorsi_dibuang(self):
        s = seri_musiman()
        for w in range(1, 53):
            s[o(2020, w)] *= 10 if w % 2 else 0.1            # kacau di 2020
        r_dengan, n1 = P.rasio_prior(s, o(2026, 14))
        r_tanpa, n2 = P.rasio_prior(s, o(2026, 14), kecuali=())
        self.assertEqual((n1, n2), (10, 12))        # 2014-2025 = 12 tahun; tanpa 2020-2021 = 10
        f = lambda w: 1 + 0.5 * math.sin(2 * math.pi * w / 52)
        harapan = f(14) / (sum(f(w) for w in (10, 11, 12, 13)) / 4)
        self.assertAlmostEqual(r_dengan, harapan, places=3)     # tahun kacau tidak ikut menghitung
        # median tahan terhadap satu tahun ekstrem, jadi R tanpa pengecualian pun tetap dekat; yang dijamin: tahun itu tidak dihitung
        self.assertAlmostEqual(r_tanpa, harapan, places=2)

    def test_butuh_minimal_tahun_dan_hanya_masa_lalu(self):
        s = seri_musiman(tahun_awal=2023, tahun_akhir=2025)
        self.assertEqual(P.rasio_prior(s, o(2026, 14))[0] is not None, True)          # 3 tahun cukup
        s2 = seri_musiman(tahun_awal=2024, tahun_akhir=2025)
        self.assertEqual(P.rasio_prior(s2, o(2026, 14)), (None, 2))                     # 2 tahun belum cukup
        r_2025, _ = P.rasio_prior(seri_musiman(), o(2025, 14))                          # 2025 tidak ikut menghitung dirinya
        s_tanpa_2025 = {k: v for k, v in seri_musiman().items() if k < o(2025, 1)}
        self.assertAlmostEqual(r_2025, P.rasio_prior(s_tanpa_2025, o(2025, 14))[0])

    def test_rasio_dibatasi(self):
        s = {}
        for y in range(2014, 2020):
            for w in range(1, 53):
                s[o(y, w)] = 1.0 if w != 14 else 50.0         # lonjakan ekstrem pada minggu 14 setiap tahun
        r, _ = P.rasio_prior(s, o(2026, 14))
        self.assertEqual(r, 2.0)                               # dipotong ke PRIOR_RASIO_MAKS

    def test_minggu_53_ditangani(self):
        s = seri_musiman()
        r, n = P.rasio_prior(s, o(2026, 53))           # 2026 punya W53; tahun-tahun sebelumnya (kebanyakan) tidak: dipakai W52
        self.assertIsNotNone(r)
        self.assertGreaterEqual(n, 3)


class BacktestTest(TestCase):
    def test_musim_stabil_prior_mengalahkan_tanpa_prior(self):
        b = P.backtest(seri_musiman(derau=0.03), 2024)
        self.assertLess(b["mae_prior"], 0.6 * b["mae_naif"])
        self.assertGreater(b["korelasi"], 0.8)

    def test_derau_murni_prior_tidak_membantu(self):
        b = P.backtest(seri_derau(), 2024)
        self.assertGreaterEqual(b["mae_prior"], 0.95 * b["mae_naif"])

    def test_tanpa_riwayat_tidak_ada_hasil(self):
        self.assertIsNone(P.backtest(seri_musiman(tahun_awal=2024, tahun_akhir=2025), 2025))


class AmbangPriorTest(TestCase):
    """Aturan cadangan: ambang = rata-rata 4 minggu x R x 1,5; baseline historis lokal tidak berubah."""

    def seri(self):
        return {o(2026, m): 10 for m in range(10, 14)} | {o(2026, 14): 20}

    def test_tanpa_prior_perilaku_semula(self):
        ambang, metode = T.ambang_manusia(self.seri(), o(2026, 14))
        self.assertEqual((ambang, metode), (15.0, "tren 4 minggu +50%"))
        self.assertTrue(T.sinyal_manusia(self.seri(), o(2026, 14))["aktif"])

    def test_musim_naik_menaikkan_ambang_dan_meredam_sinyal(self):
        h = T.sinyal_manusia(self.seri(), o(2026, 14), lambda _: (2.0, 9))
        self.assertEqual(h["ambang"], 30.0)
        self.assertFalse(h["aktif"])
        self.assertIn("prior musiman nasional (R=2.00, 9 tahun)", h["metode"])

    def test_musim_turun_menurunkan_ambang_dan_menajamkan_sinyal(self):
        s = {o(2026, m): 10 for m in range(10, 14)} | {o(2026, 14): 8}
        self.assertFalse(T.sinyal_manusia(s, o(2026, 14))["aktif"])
        h = T.sinyal_manusia(s, o(2026, 14), lambda _: (0.5, 9))
        self.assertEqual(h["ambang"], 7.5)
        self.assertTrue(h["aktif"])

    def test_prior_tanpa_nilai_kembali_ke_aturan_cadangan(self):
        h = T.sinyal_manusia(self.seri(), o(2026, 14), lambda _: (None, 1))
        self.assertEqual((h["ambang"], h["metode"]), (15.0, "tren 4 minggu +50%"))

    def test_baseline_historis_lokal_tidak_disentuh(self):
        seri = {}
        for y in (2023, 2024, 2025):
            for m in range(36, 41):
                seri[o(y, m)] = 100
        seri[o(2026, 38)] = 101
        a = T.ambang_manusia(seri, o(2026, 38))
        b = T.ambang_manusia(seri, o(2026, 38), lambda _: (2.0, 9))
        self.assertEqual(a, b)
        self.assertEqual(a[1], "historis rata-rata+2SD")

    def test_bawaan_mati_dan_hitung_sel_tidak_berubah(self):
        from django.conf import settings
        self.assertFalse(settings.PRIOR_MUSIMAN_NASIONAL)
        d = {"prior": {}, "nama": {"sentinel_pkm": "Sentinel"}, "manusia": {"3273": {("sentinel_pkm", "jumlah_ili", False): self.seri()}},
             "hewan_peristiwa": {}, "hewan_lapor": set(), "hewan_nasional": set(), "lingkungan": {}, "tag": lambda s: ""}
        h = T.hitung_sel("3273", o(2026, 14), [], d)
        self.assertTrue(h["manusia_aktif"])
        self.assertIn("tren 4 minggu +50%", h["alasan"]["manusia"][0])
        self.assertIn("[M2]", h["alasan"]["manusia"][0])
        d["prior"] = {"jumlah_ili": lambda _: (2.0, 9)}
        h2 = T.hitung_sel("3273", o(2026, 14), [], d)
        self.assertFalse(h2["manusia_aktif"])


class PriorDariBasisDataTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        Wilayah.objects.create(kode="3273", nama="Kota Bandung", jenis="Kota", provinsi="Uji", geojson=GEO)

    def isi_nasional(self, s, kasus="ili_kasus", penyebut="ili_kunjungan"):
        sumber = SumberData.objects.get(pk="who_fluid")
        objek = []
        for ordinal, laju in s.items():
            t, m, _ = date.fromordinal(ordinal).isocalendar()
            objek.append(SeriKonteks(sumber=sumber, tingkat="nasional", kode="IDN", nama="Indonesia", indikator=kasus,
                                     tahun=t, minggu=m, nilai=laju * 50000))
            objek.append(SeriKonteks(sumber=sumber, tingkat="nasional", kode="IDN", nama="Indonesia", indikator=penyebut,
                                     tahun=t, minggu=m, nilai=50000))
        SeriKonteks.objects.bulk_create(objek)

    def test_seri_nasional_memakai_laju_bukan_kasus_mentah(self):
        self.isi_nasional(seri_musiman(tahun_awal=2024, tahun_akhir=2025, basis=0.02))
        s = P.seri_nasional("jumlah_ili")
        self.assertAlmostEqual(s[o(2025, 13)], 0.02 * (1 + 0.5 * math.sin(2 * math.pi * 13 / 52)), places=6)
        self.assertEqual(P.seri_nasional("jumlah_sari"), {})            # SARI belum ada
        self.assertEqual(P.seri_nasional("jumlah_ili", "sintetis"), {})  # mode lain tidak tercampur

    def test_bangun_prior_hanya_untuk_indikator_yang_punya_seri(self):
        self.isi_nasional(seri_musiman())
        fn = P.bangun_prior("publik")
        self.assertEqual(set(fn), {"jumlah_ili"})
        r, n = fn["jumlah_ili"](o(2026, 14))
        self.assertGreater(r, 1)
        self.assertEqual(fn["jumlah_ili"](o(2026, 14)), (r, n))         # cache

    @override_settings(PRIOR_MUSIMAN_NASIONAL=True)
    def test_muat_membangun_prior_hanya_bila_dinyalakan_dan_bukan_sintetis(self):
        self.isi_nasional(seri_musiman())
        self.assertEqual(set(T._muat("publik")["prior"]), {"jumlah_ili"})
        self.assertEqual(T._muat("sintetis")["prior"], {})

    def test_muat_tanpa_pengaturan_tidak_membangun_prior(self):
        self.isi_nasional(seri_musiman())
        self.assertEqual(T._muat("publik")["prior"], {})


class PerintahBandingkanPriorTest(PriorDariBasisDataTest):
    def jalankan(self, *args):
        out = StringIO()
        call_command("bandingkan_prior", *args, stdout=out)
        return out.getvalue()

    def isi_lokal(self, nilai):
        awal = o(2026, 1)
        for i, v in enumerate(nilai):
            t, m, _ = date.fromordinal(awal + 7 * i).isocalendar()
            DataManusia.objects.create(wilayah_id="3273", tahun=t, minggu=m, sumber_id="sentinel_pkm", jumlah_ili=v)

    def test_musim_stabil_disimpulkan_layak_dipertimbangkan(self):
        self.isi_nasional(seri_musiman(derau=0.03))
        self.isi_lokal([10] * 20)
        teks = self.jalankan("--tahun-uji", "3")
        self.assertIn("1. Uji luar-sampel", teks)
        self.assertIn("prior lebih baik", teks)
        self.assertIn("layak dipertimbangkan", teks)
        self.assertIn("2. Dampak ke lapisan manusia", teks)
        self.assertIn("Titik seri-minggu dinilai: 20", teks)

    def test_derau_murni_disimpulkan_tidak_didukung(self):
        self.isi_nasional(seri_derau())
        self.isi_lokal([10] * 20)
        teks = self.jalankan("--tahun-uji", "3")
        self.assertIn("TIDAK didukung data", teks)
        self.assertIn("PRIOR_MUSIMAN_NASIONAL=0", teks)

    def test_tanpa_seri_nasional_memberi_petunjuk(self):
        teks = self.jalankan()
        self.assertIn("tidak ada seri nasional FluID", teks)
        self.assertIn("Tidak ada seri nasional untuk dijadikan prior", teks)

    def test_perintah_tidak_mengubah_pengaturan_atau_basis_data(self):
        from django.conf import settings
        self.isi_nasional(seri_musiman(derau=0.03))
        self.isi_lokal([10] * 20)
        n = (DataManusia.objects.count(), SeriKonteks.objects.count())
        self.jalankan()
        self.assertFalse(settings.PRIOR_MUSIMAN_NASIONAL)
        self.assertEqual(n, (DataManusia.objects.count(), SeriKonteks.objects.count()))
