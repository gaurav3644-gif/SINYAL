"""Uji konektor sentinel ILI/SARI (TANPA jaringan). Fixture = tab WEEKLY ASLI yang diunduh 22-10-2026:
Puskesmas Padasuka (PKM_BDG_001) dan RSUP Hasan Sadikin (RS_BDG_001).
"""
from datetime import date
from pathlib import Path
from unittest import mock

from django.test import TestCase

from . import triangulasi as T
from .konektor import KONEKTOR, sentinel
from .konektor.dasar import GagalAmbil, Pengambil, TidakAda
from .konektor.sentinel_lokasi import PKM, RS
from .models import DataManusia, SelSkor, Wilayah
from .sumber import pastikan_sumber

FX = Path(__file__).parent / "fixtures_publik"
GEO = {"type": "Polygon", "coordinates": [[[106.0, -7.0], [107.0, -7.0], [107.0, -6.0], [106.0, -6.0], [106.0, -7.0]]]}


def baca(nama):
    return (FX / nama).read_bytes()


class MingguIsoTest(TestCase):
    def test_minggu_mulai_minggu_dipetakan_ke_iso_lewat_senin(self):
        # "week 36" sumber dimulai Minggu 6 Sep 2026; Senin 7 Sep = ISO 2026-W37 (bukan W36)
        self.assertEqual(sentinel.minggu_iso(date(2026, 9, 6)), (2026, 37))
        self.assertEqual(sentinel.minggu_iso(date(2026, 10, 11)), (2026, 42))

    def test_batas_tahun_dan_w53(self):
        self.assertEqual(sentinel.minggu_iso(date(2026, 12, 27)), (2026, 53))   # Senin 28 Des = W53
        self.assertEqual(sentinel.minggu_iso(date(2027, 1, 3)), (2027, 1))      # Senin 4 Jan 2027 = W01

    def test_bukan_hari_minggu_ditolak(self):
        with self.assertRaises(ValueError):
            sentinel.minggu_iso(date(2026, 9, 7))    # Senin


class ParseWeeklyTest(TestCase):
    def test_puskesmas_padasuka_nilai_asli(self):
        seri, warn = sentinel.parse_weekly(baca("sentinel_PKM_BDG_001_WEEKLY.csv"), "PKM_BDG_001", sentinel.KOLOM_PKM)
        self.assertEqual(seri[(2026, 37)]["kasus"], 6)         # 6 kasus ILI, minggu sumber 36
        self.assertEqual(seri[(2026, 42)]["kasus"], 4)         # minggu sumber 41, data terakhir
        self.assertEqual(seri[(2026, 42)]["spesimen"], 4)
        self.assertEqual(min(seri), (2026, 2))                 # data pertama: minggu sumber mulai 4 Jan 2026 = ISO W02
        self.assertEqual(warn, [])

    def test_rumah_sakit_dan_revisi_ganda_memakai_baris_terbawah(self):
        seri, _ = sentinel.parse_weekly(baca("sentinel_RS_BDG_001_WEEKLY.csv"), "RS_BDG_001", sentinel.KOLOM_RS)
        self.assertEqual(seri[(2026, 42)]["kasus"], 28)
        # minggu sumber mulai 11 Jan 2026 tercatat dua kali (0 lalu 16, timestamp sama) -> baris terbawah = 16
        self.assertEqual(seri[(2026, 3)]["kasus"], 16)
        # 43 baris - 2 minggu ganda = 41 minggu unik
        self.assertEqual(len(seri), 41)

    def test_tab_salah_atau_format_berubah_gagal_keras(self):
        # berkas ILI dibaca dengan kolom SARI -> kolom wajib tidak ada
        with self.assertRaises(ValueError) as e:
            sentinel.parse_weekly(baca("sentinel_PKM_BDG_001_WEEKLY.csv"), "PKM_BDG_001", sentinel.KOLOM_RS)
        self.assertIn("cases_sari_total", str(e.exception))
        # gviz mengembalikan tab pertama (kosong/HTML) bila nama tab tidak ada
        with self.assertRaises(ValueError):
            sentinel.parse_weekly(b"<html>Sheet not found</html>", "PKM_BDG_001", sentinel.KOLOM_PKM)

    def test_site_id_tidak_cocok_ditolak(self):
        with self.assertRaises(ValueError) as e:
            sentinel.parse_weekly(baca("sentinel_PKM_BDG_001_WEEKLY.csv"), "PKM_LAIN_001", sentinel.KOLOM_PKM)
        self.assertIn("site_id", str(e.exception))

    def test_format_gviz_header_berkutip_dan_kolom_kosong(self):
        teks = baca("sentinel_PKM_BDG_001_WEEKLY.csv").decode("utf-8").splitlines()
        gviz = []
        for i, baris in enumerate(teks):
            sel = baris.split(",")
            gviz.append(",".join(f'"{s}"' for s in sel) + ',"","",""')
        seri, _ = sentinel.parse_weekly(("\n".join(gviz)).encode(), "PKM_BDG_001", sentinel.KOLOM_PKM)
        self.assertEqual(seri[(2026, 37)]["kasus"], 6)

    def test_sel_kosong_adalah_none_bukan_nol(self):
        teks = ("site_id,year,week,week_start,cases_ILI_total,specimen_ILI_total\n"
                "PKM_X,2026,36,2026-09-06,,\n"
                "PKM_X,2026,37,2026-09-13,5,\n")
        seri, _ = sentinel.parse_weekly(teks, "PKM_X", sentinel.KOLOM_PKM)
        self.assertEqual(seri[(2026, 38)], {"kasus": 5, "spesimen": None})
        self.assertNotIn((2026, 37), seri)          # baris semua-kosong dibuang, bukan dianggap 0

    def test_week_start_bukan_minggu_dilewati_dengan_peringatan(self):
        teks = ("site_id,year,week,week_start,cases_ILI_total,specimen_ILI_total\n"
                "PKM_X,2026,36,2026-09-07,5,5\n"
                "PKM_X,2026,37,2026-09-13,6,6\n")
        seri, warn = sentinel.parse_weekly(teks, "PKM_X", sentinel.KOLOM_PKM)
        self.assertEqual(list(seri), [(2026, 38)])
        self.assertTrue(any("bukan hari Minggu" in w for w in warn))


class AgregatTest(TestCase):
    def test_dua_fasilitas_satu_kota_dijumlahkan(self):
        a = {(2026, 30): {"kasus": 5, "spesimen": 5}, (2026, 31): {"kasus": 7, "spesimen": None}}
        b = {(2026, 30): {"kasus": 3, "spesimen": 2}}
        hasil = sentinel.jumlahkan_per_wilayah([("6471", a), ("6471", b), ("3273", a)])
        self.assertEqual(hasil[("6471", 2026, 30)], {"kasus": 8, "spesimen": 7, "lokasi": 2})
        self.assertEqual(hasil[("6471", 2026, 31)], {"kasus": 7, "spesimen": None, "lokasi": 1})
        self.assertEqual(hasil[("3273", 2026, 30)]["lokasi"], 1)


class DaftarLokasiTest(TestCase):
    def test_tanpa_duplikat_dan_kode_ada_di_referensi_nasional(self):
        import json
        from django.conf import settings
        ref = {r[0] for r in json.load(open(settings.BASE_DIR / "data" / "referensi_kemendagri_nasional.json",
                                            encoding="utf-8"))["wilayah"]}
        semua = PKM + RS
        self.assertEqual(len({s[0] for s in semua}), len(semua))      # site_id unik
        self.assertEqual(len({s[2] for s in semua}), len(semua))      # ID spreadsheet unik
        self.assertEqual([s[0] for s in semua if s[3] not in ref], [])
        self.assertTrue(all(s[0].startswith("PKM_") for s in PKM) and all(s[0].startswith("RS_") for s in RS))
        self.assertFalse([s for s in semua if "DUMMY" in s[0] or "HUSADA" in s[0]])


class KonektorSentinelTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for kode, nama in (("3273", "Kota Bandung"), ("3171", "Jakarta Pusat")):
            Wilayah.objects.create(kode=kode, nama=nama, jenis="Kota", provinsi="Uji", geojson=GEO)

    def palsu(self, url, **kw):
        sheet = url.split("/d/")[1].split("/")[0]
        for site, _, sid, _, _ in PKM + RS:
            if sid == sheet:
                if site == "PKM_BDG_001":
                    return baca("sentinel_PKM_BDG_001_WEEKLY.csv"), None
                if site == "RS_BDG_001":
                    return baca("sentinel_RS_BDG_001_WEEKLY.csv"), None
                raise TidakAda(f"404 {url}")
        raise AssertionError(f"URL tak terduga {url}")

    def test_pkm_menyimpan_ili_per_kota_dan_melewati_lokasi_di_luar_master(self):
        with mock.patch.object(Pengambil, "ambil", self.palsu):
            t = KONEKTOR["sentinel_pkm"]().jalankan()
        self.assertEqual(t.status, "sebagian")          # banyak lokasi lain: tak ada di master / 404
        self.assertEqual(t.detail["lokasi_terbaca"], 1)
        self.assertGreater(t.detail["n_di_luar_master"], 30)
        o = DataManusia.objects.get(wilayah_id="3273", tahun=2026, minggu=37, sumber_id="sentinel_pkm")
        self.assertEqual((o.jumlah_ili, o.spesimen_diperiksa, o.is_sintetis), (6, 6, False))
        self.assertIsNone(o.jumlah_sari)
        self.assertEqual(DataManusia.objects.filter(sumber_id="sentinel_pkm").count(), 41)   # 41 minggu unik

    def test_rs_mengisi_sari_dan_sumber_terpisah_dari_pkm(self):
        with mock.patch.object(Pengambil, "ambil", self.palsu):
            KONEKTOR["sentinel_pkm"]().jalankan()
            KONEKTOR["sentinel_rs"]().jalankan()
        pkm = DataManusia.objects.get(wilayah_id="3273", tahun=2026, minggu=42, sumber_id="sentinel_pkm")
        rs = DataManusia.objects.get(wilayah_id="3273", tahun=2026, minggu=42, sumber_id="sentinel_rs")
        self.assertEqual((pkm.jumlah_ili, pkm.jumlah_sari), (4, None))
        self.assertEqual((rs.jumlah_sari, rs.jumlah_ili), (28, None))

    def test_jalankan_ulang_upsert_tanpa_menggandakan(self):
        with mock.patch.object(Pengambil, "ambil", self.palsu):
            KONEKTOR["sentinel_rs"]().jalankan()
            n = DataManusia.objects.count()
            KONEKTOR["sentinel_rs"]().jalankan()
        self.assertEqual(DataManusia.objects.count(), n)

    def test_sejak_membatasi_minggu(self):
        with mock.patch.object(Pengambil, "ambil", self.palsu):
            KONEKTOR["sentinel_rs"](sejak=(2026, 40)).jalankan()
        self.assertEqual(sorted(DataManusia.objects.values_list("minggu", flat=True)), [40, 41, 42])

    def test_satu_lokasi_gagal_tidak_menghentikan_lokasi_lain(self):
        sheet_jkp = next(s[2] for s in PKM if s[0] == "PKM_JKP_001")

        def sebagian(_pengambil, url, **kw):
            if sheet_jkp in url:
                raise GagalAmbil("koneksi ditolak")
            return self.palsu(url)
        with mock.patch.object(Pengambil, "ambil", sebagian):
            t = KONEKTOR["sentinel_pkm"]().jalankan()
        self.assertEqual(t.status, "sebagian")
        self.assertTrue(any("PKM_JKP_001" in g for g in t.galat))
        self.assertTrue(DataManusia.objects.filter(wilayah_id="3273", sumber_id="sentinel_pkm").exists())

    def test_data_sentinel_masuk_lapisan_manusia_skor(self):
        """Lonjakan nyata di sentinel mengaktifkan lapisan manusia (aturan tren 4 minggu +50%, min 5 kasus)."""
        with mock.patch.object(Pengambil, "ambil", self.palsu):
            KONEKTOR["sentinel_rs"]().jalankan()
        T.hitung_ulang_semua()
        sel = {(s.wilayah_id, s.minggu): s for s in SelSkor.objects.filter(wilayah_id="3273")}
        self.assertTrue(sel[("3273", 42)].ada_data_manusia)
