"""Uji konektor WorldPop dengan raster kecil buatan sendiri (tanpa mengunduh apa pun)."""
import tempfile
from pathlib import Path
from unittest import mock

from django.test import TestCase

from .konektor import worldpop as W
from .konektor.dasar import GagalAmbil
from .models import PendudukWilayah, SumberData, Wilayah
from .sumber import pastikan_sumber


def kotak(x0, y0, x1, y1):
    return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}


# raster 20x20, piksel 0,1 derajat, sudut kiri-atas (100,0); nilai 10 per piksel; 2x2 piksel pojok kiri-atas = nodata
GEOM = {
    "A": kotak(100.5, -1.5, 101.5, -0.5),      # 10x10 piksel utuh -> 1000
    "B": kotak(100.0, -0.4, 100.4, 0.0),       # 4x4 piksel, 4 di antaranya nodata -> 120
    "C": kotak(120.0, -1.0, 121.0, 0.0),       # di luar raster -> dilewati
    "D": kotak(100.52, -0.53, 100.53, -0.52),  # lebih kecil dari satu piksel -> memakai piksel yang tersentuh -> 10
}


def buat_raster(path):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    arr = np.full((20, 20), 10.0, dtype="float32")
    arr[0:2, 0:2] = -99999
    with rasterio.open(path, "w", driver="GTiff", height=20, width=20, count=1, dtype="float32", crs="EPSG:4326",
                       transform=from_origin(100.0, 0.0, 0.1, 0.1), nodata=-99999) as d:
        d.write(arr, 1)


class JumlahPerWilayahTest(TestCase):
    def test_penjumlahan_nodata_dan_wilayah_kecil(self):
        import rasterio
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kecil.tif"
            buat_raster(p)
            with rasterio.open(p) as ds:
                h = W.jumlah_per_wilayah(ds, GEOM)
        self.assertEqual(h["A"], 1000.0)
        self.assertEqual(h["B"], 120.0)          # piksel nodata tidak dihitung
        self.assertEqual(h["D"], 10.0)
        self.assertNotIn("C", h)

    def test_batas_geometri_multipolygon(self):
        g = {"type": "MultiPolygon", "coordinates": [kotak(1, 2, 3, 4)["coordinates"], kotak(10, -5, 11, -4)["coordinates"]]}
        self.assertEqual(W.batas_geometri(g), (1, -5, 11, 4))


class KonektorTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        pastikan_sumber()
        for kode in ("3201", "3271", "3301", "3302"):
            Wilayah.objects.create(kode=kode, nama=f"Wil {kode}", jenis="Kabupaten", provinsi="Uji", geojson=kotak(0, 0, 1, 1))
        Wilayah.objects.filter(kode="3201").update(geojson=GEOM["A"])
        Wilayah.objects.filter(kode="3271").update(geojson=GEOM["B"])
        Wilayah.objects.filter(kode="3301").update(geojson=GEOM["C"])
        Wilayah.objects.filter(kode="3302").update(geojson=GEOM["D"])

    def jalankan(self, tmp, **opsi):
        p = Path(tmp) / "kecil.tif"
        if not p.exists():
            buat_raster(p)
        k = W.WorldPop(opsi=opsi)
        with mock.patch.object(W, "SANITAS_NASIONAL", (0, 10 ** 12)), mock.patch.object(k, "_unduh", return_value=p) as unduh:
            k.tarik(object())
        return k, unduh

    def test_simpan_penduduk_dan_lewati_yang_di_luar_raster(self):
        with tempfile.TemporaryDirectory() as tmp:
            k, _ = self.jalankan(tmp)
        d = {p.wilayah_id: p.jumlah for p in PendudukWilayah.objects.all()}
        self.assertEqual(d, {"3201": 1000, "3271": 120, "3302": 10})
        self.assertEqual((k.baris, k.data_awal, k.data_akhir), (3, "2020", "2020"))
        self.assertTrue(any("3301" in g for g in k.galat))      # peringatan: tidak ada piksel di dalam poligon

    def test_tarikan_kedua_tidak_mengunduh_ulang(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.jalankan(tmp)
            k, unduh = self.jalankan(tmp)
        unduh.assert_not_called()
        self.assertEqual(k.baris, 3)
        self.assertIn("sudah ada", k.detail["catatan"])

    def test_paksa_menghitung_ulang(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.jalankan(tmp)
            PendudukWilayah.objects.update(jumlah=1)
            k, unduh = self.jalankan(tmp, paksa=True)
        unduh.assert_called_once()
        self.assertEqual(PendudukWilayah.objects.get(wilayah_id="3201").jumlah, 1000)

    def test_total_tak_wajar_ditolak_dan_tidak_disimpan(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "kecil.tif"
            buat_raster(p)
            k = W.WorldPop()
            with mock.patch.object(k, "_unduh", return_value=p):     # rentang bawaan 200-330 juta -> 1130 ditolak
                with self.assertRaises(GagalAmbil):
                    k.tarik(object())
        self.assertEqual(PendudukWilayah.objects.count(), 0)

    def test_terdaftar_sebagai_konektor_dan_sumber(self):
        from .konektor import KONEKTOR, LISENSI
        self.assertIn("worldpop", KONEKTOR)
        self.assertIn("CC BY 4.0", LISENSI["worldpop_ppp"])
        self.assertTrue(SumberData.objects.filter(pk="worldpop_ppp").exists())
