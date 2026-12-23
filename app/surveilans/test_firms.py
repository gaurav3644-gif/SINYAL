"""Uji konektor NASA FIRMS tanpa jaringan: geometri, agregasi, pemakaian kunci, dan kunci tidak bocor."""
from datetime import date
from unittest import mock

from django.test import TestCase, override_settings

from .konektor import firms as F
from .models import ArsipSumber, PeriodeLaporan, SumberData, TitikPanasMingguan, Wilayah
from .sumber import pastikan_sumber

KUNCI = "abcdef0123456789abcdef0123456789"


def kotak(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


def csv_titik(*baris):
    kepala = "latitude,longitude,bright_ti4,scan,track,acq_date,acq_time,satellite,instrument,confidence,version,bright_ti5,frp,daynight"
    return "\n".join([kepala] + [f"{lat},{lon},330,0.4,0.4,{tgl},440,N21,VIIRS,{conf},2.0NRT,300,{frp},D"
                                 for lat, lon, tgl, conf, frp in baris]) + "\n"


class GeometriTest(TestCase):
    def test_titik_dalam_dan_di_lubang(self):
        pl = [kotak(0, 0, 10, 10)["coordinates"][0], kotak(4, 4, 6, 6)["coordinates"][0]]
        self.assertTrue(F.dalam_poligon(2, 2, pl))
        self.assertFalse(F.dalam_poligon(5, 5, pl))       # di lubang
        self.assertFalse(F.dalam_poligon(11, 5, pl))

    def test_indeks_ruang_memilih_wilayah_yang_tepat(self):
        idx = F.Indeks({"A": kotak(100, -2, 101, -1), "B": kotak(101, -2, 102, -1)})
        self.assertEqual(idx.cari(100.5, -1.5), "A")
        self.assertEqual(idx.cari(101.5, -1.5), "B")
        self.assertIsNone(idx.cari(110, 0))

    def test_agregasi_membuang_rendah_dan_menghitung_di_luar_wilayah(self):
        idx = F.Indeks({"A": kotak(100, -2, 101, -1)})
        titik = F.baca_csv(csv_titik((-1.5, 100.5, "2026-11-02", "n", 3.0),     # Senin 2026-W45? (lihat isocalendar)
                                     (-1.5, 100.6, "2026-11-03", "h", 5.0),
                                     (-1.6, 100.7, "2026-11-03", "l", 9.0),      # rendah: dibuang
                                     (5.0, 120.0, "2026-11-03", "n", 1.0)))      # di luar kab/kota
        per, info = F.agregasi_mingguan(titik, idx)
        t, m, _ = date(2026, 11, 3).isocalendar()
        self.assertEqual(per[(t, m, "A")], [2, 8.0])
        self.assertEqual(info[(t, m)], {"total": 3, "luar": 1, "rendah": 1})

    def test_csv_bukan_firms_ditolak(self):
        with self.assertRaises(F.GagalAmbil):
            F.baca_csv("Invalid MAP_KEY.")


class _Resp:
    def __init__(self, teks, status=200):
        self.text, self.content, self.status_code = teks, teks.encode(), status


@override_settings(FIRMS_MAP_KEY=KUNCI, FIRMS_MINGGU_AWAL=2)
class KonektorTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        Wilayah.objects.create(kode="3201", nama="Kab. A", jenis="Kabupaten", provinsi="Uji", geojson=kotak(100, -2, 101, -1))

    def _ambil(self, balasan):
        a = mock.MagicMock()
        a.unduhan = 0
        a.sesi.get.side_effect = balasan
        a.tarikan = None
        a._arsipkan.side_effect = lambda url, isi, tipe: ArsipSumber.objects.create(
            konektor="firms", url=url, sha256="0" * 64, path="x", ukuran=len(isi), tipe=tipe)
        return a

    def test_tanpa_kunci_dilewati_dengan_pesan_jelas(self):
        with override_settings(FIRMS_MAP_KEY=""):
            k = F.Firms()
            k.tarik(object())
        self.assertEqual(k.baris, 0)
        self.assertTrue(any("FIRMS_MAP_KEY belum diisi" in g for g in k.galat))

    def test_simpan_mingguan_dan_catat_minggu_yang_ditarik(self):
        sen = date(2026, 11, 2)
        csv = csv_titik((-1.5, 100.5, "2026-11-04", "n", 2.0), (-1.5, 100.6, "2026-11-05", "h", 4.0))
        a = self._ambil(lambda url, timeout=0: _Resp(csv if url.endswith("/2026-11-02") else csv_titik()))
        k = F.Firms(opsi={"akhir": date(2026, 11, 15)})
        k.sejak = (2026, 45)                      # Senin 2026-11-02
        with mock.patch.object(F.time, "sleep"):
            k.tarik(a)
        r = TitikPanasMingguan.objects.get()
        self.assertEqual((r.wilayah_id, r.tahun, r.minggu, r.jumlah, r.frp_total), ("3201", 2026, 45, 2, 6.0))
        self.assertTrue(PeriodeLaporan.objects.filter(sumber_id="firms_viirs", tahun=2026, minggu=45).exists())
        self.assertEqual((k.data_awal, k.data_akhir), ("2026-W45", "2026-W46"))     # W46 lengkap (sampai 15 Nov) tanpa titik
        self.assertEqual(sen.isocalendar()[1], 45)

    def test_kunci_tidak_bocor_ke_arsip_atau_pesan_galat(self):
        a = self._ambil(lambda url, timeout=0: _Resp(f"Invalid MAP_KEY {KUNCI}", status=403))
        k = F.Firms(opsi={"akhir": date(2026, 11, 15)})
        k.sejak = (2026, 45)
        with mock.patch.object(F.time, "sleep"):
            with self.assertRaises(F.GagalAmbil) as cm:
                k.tarik(a)
        self.assertNotIn(KUNCI, str(cm.exception))
        self.assertIn("***", str(cm.exception))

    def test_url_arsip_memakai_penanda_bukan_kunci(self):
        csv = csv_titik((-1.5, 100.5, "2026-11-04", "n", 2.0))
        a = self._ambil(lambda url, timeout=0: _Resp(csv))
        k = F.Firms(opsi={"akhir": date(2026, 11, 15)})
        k.sejak = (2026, 45)
        with mock.patch.object(F.time, "sleep"):
            k.tarik(a)
        urls = list(ArsipSumber.objects.values_list("url", flat=True))
        self.assertTrue(urls)
        self.assertTrue(all(KUNCI not in u and "{MAP_KEY}" in u for u in urls))

    def test_terdaftar(self):
        from .konektor import KONEKTOR, LISENSI
        self.assertIn("firms", KONEKTOR)
        self.assertIn("acknowledge", LISENSI["firms_viirs"])
        self.assertTrue(SumberData.objects.filter(pk="firms_viirs").exists())
