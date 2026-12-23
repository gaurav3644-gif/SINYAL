"""CHIRPS harian 0,05° (UCSB Climate Hazards Center) -> curah hujan MINGGUAN rata-rata poligon kab/kota.

Versi (setting CHIRPS_VERSI):
- "3" (bawaan): CHIRPS v3.0 daily/final/sat — penerus resmi; produksi CHIRPS v2 berakhir setelah Desember 2026
  (README CHC). Nilai harian v3 "sat" = total pentad yang dipecah memakai pola harian IMERG, jadi andalkan total
  MINGGUAN, bukan hari tunggal. v3 memakai koreksi undercatch penakar -> umumnya lebih basah daripada v2.
  Disimpan dengan kode sumber `chirps_v3` (baseline tidak dicampur dengan v2).
- "2": CHIRPS 2.0 (COG + cadangan tif.gz), kode sumber `chirps`. Hanya untuk kompatibilitas data lama.

Cara kerja (hemat unduhan):
- Hanya potongan bbox Indonesia (94,95–141,05 BT; 11,05 LS–6,05 LU; ~922 x 342 piksel) yang dibaca dengan HTTP
  range request (GDAL /vsicurl/); v2 punya cadangan tifs/p05/*.tif.gz (unduh penuh ~3 MB lalu dipotong).
- Potongan harian disimpan sebagai GeoTIFF terkompresi (arsip_publik/chirps/potongan/...), dicatat di ArsipSumber
  dengan SHA-256 -> tarik ulang tidak mengunduh lagi.
- Rata-rata poligon: piksel yang pusatnya di dalam poligon kab/kota (rasterisasi sekali);
  kab/kota yang lebih kecil dari 1 piksel memakai piksel yang tersentuh (all_touched), lalu piksel titik pusat.
  Piksel nodata (laut) diabaikan.
- Mingguan = JUMLAH 7 nilai harian (mm/minggu), hanya minggu ISO lengkap (7 hari berdata).
Lisensi: CHIRPS dirilis ke domain publik oleh UCSB CHC; sitasi: Funk et al. 2015, Scientific Data 2:150066
(v3: sitasi CHIRPS v3.0, CHC UCSB). Dependensi opsional: rasterio + numpy (requirements-konektor.txt); bila
tidak terpasang, konektor ini gagal dengan pesan jelas tanpa mengganggu konektor lain.
"""
import gzip
import os
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings

from ..models import ArsipSumber, DataLingkungan, SumberData, Wilayah
from .dasar import Konektor, TidakAda

import logging

logging.getLogger("rasterio._env").setLevel(logging.CRITICAL)

URL_V3 = ("https://data.chc.ucsb.edu/products/CHIRPS/v3.0/daily/final/sat/{y}/"
          "chirps-v3.0.sat.{y}.{m:02d}.{d:02d}.tif")
URL_COG = "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_daily/cogs/p05/{y}/chirps-v2.0.{y}.{m:02d}.{d:02d}.cog"
URL_TIF = "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_daily/tifs/p05/{y}/chirps-v2.0.{y}.{m:02d}.{d:02d}.tif.gz"
BBOX = (94.95, -11.05, 141.05, 6.05)
RES = 0.05
LISENSI_CHIRPS = ("CHIRPS (UCSB Climate Hazards Center), domain publik; sitasi Funk et al. 2015, "
                  "Sci Data 2:150066 dan CHIRPS v3.0 (CHC UCSB).")


def versi():
    return str(getattr(settings, "CHIRPS_VERSI", "3"))


def kode_sumber():
    return "chirps_v3" if versi() == "3" else "chirps"


class _NP:
    """numpy dimuat saat dipakai (dependensi opsional)."""
    def __getattr__(self, nama):
        import numpy
        return getattr(numpy, nama)


np = _NP()
AWAL_DEFAULT = date(2024, 1, 1)


def grid_transform():
    from rasterio.transform import from_origin
    x0 = -180 + round((BBOX[0] + 180) / RES) * RES
    y0 = 50 - round((50 - BBOX[3]) / RES) * RES
    w = round((BBOX[2] - x0) / RES)
    h = round((y0 - BBOX[1]) / RES)
    return from_origin(x0, y0, RES, RES), (h, w)


def indeks_wilayah(wilayah, transform, shape):
    """{kode: array indeks piksel datar} memakai rasterisasi pusat piksel, cadangan all_touched/titik."""
    from rasterio.features import geometry_mask
    out = {}
    for w in wilayah:
        idx = np.flatnonzero(geometry_mask([w.geojson], out_shape=shape, transform=transform, invert=True))
        if idx.size == 0:
            idx = np.flatnonzero(geometry_mask([w.geojson], out_shape=shape, transform=transform, invert=True,
                                               all_touched=True))
        if idx.size == 0 and w.titik_lon is not None:
            c, r = ~transform * (w.titik_lon, w.titik_lat)
            r, c = int(r), int(c)
            if 0 <= r < shape[0] and 0 <= c < shape[1]:
                idx = np.array([r * shape[1] + c])
        if idx.size:
            out[w.kode] = idx
    return out


def rata_wilayah(arr, indeks):
    datar = arr.ravel()
    hasil = {}
    for kode, idx in indeks.items():
        v = datar[idx]
        v = v[(v >= 0) & np.isfinite(v)]
        if v.size:
            hasil[kode] = float(v.mean())
    return hasil


def jumlah_mingguan(harian):
    """{date: {kode: mm}} -> {(tahun, minggu, kode): (mm_minggu, hari)} hanya minggu lengkap 7 hari."""
    kel = defaultdict(list)
    for d, per in harian.items():
        t, m, _ = d.isocalendar()
        for kode, v in per.items():
            kel[(t, m, kode)].append(v)
    return {k: (round(sum(v), 2), len(v)) for k, v in kel.items() if len(v) == 7}


def _env():
    ca = {}
    try:   # Windows: curl di dalam GDAL kadang tidak menemukan sertifikat CA -> pakai bundel certifi (ikut requests)
        import certifi
        ca = {"CURL_CA_BUNDLE": certifi.where()}
    except ImportError:
        pass
    return {**ca, "GDAL_HTTP_USERAGENT": settings.KONEKTOR_USER_AGENT, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
            "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".cog,.tif,.gz", "GDAL_HTTP_MAX_RETRY": "3",
            "GDAL_HTTP_RETRY_DELAY": "3", "GDAL_HTTP_TIMEOUT": "90", "VSI_CACHE": "FALSE"}


def _potong(ds, transform, shape):
    from rasterio.windows import from_bounds
    x0, y0 = transform.c, transform.f
    win = from_bounds(x0, y0 - shape[0] * RES, x0 + shape[1] * RES, y0, ds.transform).round_offsets().round_lengths()
    a = ds.read(1, window=win, boundless=True, fill_value=-9999).astype("float32")
    return a[: shape[0], : shape[1]]


class Chirps(Konektor):
    kode = "chirps"
    nama = "CHIRPS v3.0 — curah hujan harian 0,05° (rata-rata poligon kab/kota)"
    sumber_data = "chirps_v3"   # versi 2 (CHIRPS_VERSI=2) menyimpan ke sumber "chirps"
    butuh = ("numpy", "rasterio")
    tingkat = "kabupaten"
    resolusi = "harian -> mingguan"
    url_info = "https://www.chc.ucsb.edu/data/chirps"
    lisensi = LISENSI_CHIRPS

    def _ambil_hari(self, d, transform, shape, ambil):
        import rasterio
        from rasterio.io import MemoryFile
        if versi() == "3":
            url = URL_V3.format(y=d.year, m=d.month, d=d.day)
            pesan = ""
            for percobaan in range(3):   # bacaan raster lewat HTTP kadang terpotong ("got N bytes, expected M"); ulangi
                try:
                    with rasterio.Env(**_env()):
                        with rasterio.open("/vsicurl/" + url) as ds:
                            return d, _potong(ds, transform, shape), url, None
                except Exception as e:
                    pesan = str(e)
                    if any(x in pesan for x in ("404", "403", "does not exist", "not recognized")):
                        return d, None, url, "belum tersedia"
                    time.sleep(3 * (percobaan + 1))
            return d, None, url, f"{pesan} (gagal setelah 3 percobaan)"
        url = URL_COG.format(y=d.year, m=d.month, d=d.day)
        try:
            with rasterio.Env(**_env()):
                with rasterio.open("/vsicurl/" + url) as ds:
                    return d, _potong(ds, transform, shape), url, None
        except Exception as e:
            pesan = str(e)
            # berkas yang belum terbit dijawab 404 atau 403 (gaya S3)
            if "404" not in pesan and "403" not in pesan and "does not exist" not in pesan and "not recognized" not in pesan:
                cog_galat = pesan
            else:
                cog_galat = None
        url2 = URL_TIF.format(y=d.year, m=d.month, d=d.day)
        try:
            isi, _ = ambil.ambil(url2, timeout=120, coba=3, arsipkan=False)
        except TidakAda:
            return d, None, url2, "belum tersedia" if cog_galat is None else cog_galat
        except Exception as e:
            return d, None, url2, str(e)
        with MemoryFile(gzip.decompress(isi)) as mf, mf.open() as ds:
            return d, _potong(ds, transform, shape), url2, None

    def _simpan_potongan(self, d, arr, url, transform, ambil):
        import hashlib
        import rasterio
        akar = Path(settings.MEDIA_ROOT) / "arsip_publik" / "chirps" / "potongan" / str(d.year)
        akar.mkdir(parents=True, exist_ok=True)
        p = akar / f"chirps-v{versi()}.0.{d:%Y.%m.%d}_IDN.tif"
        with rasterio.open(p, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                           dtype="float32", crs="EPSG:4326", transform=transform, nodata=-9999,
                           compress="deflate", predictor=3) as dst:
            dst.write(arr, 1)
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        ArsipSumber.objects.create(konektor=self.kode, url=url, sha256=h, path=str(p), ukuran=p.stat().st_size,
                                   tipe="image/tiff; potongan bbox Indonesia", tarikan=ambil.tarikan)

    def tarik(self, ambil):
        import rasterio
        transform, shape = grid_transform()
        awal = AWAL_DEFAULT
        if self.sejak:
            awal = date.fromisocalendar(self.sejak[0], self.sejak[1], 1)
        if self.opsi.get("awal"):
            awal = self.opsi["awal"]
        akhir = self.opsi.get("akhir") or date.today() - timedelta(days=1)
        # mulai dari Senin agar minggu ISO pertama lengkap
        awal = awal - timedelta(days=awal.weekday())
        wil = list(Wilayah.objects.all())
        if settings.KONEKTOR_PROVINSI:
            wil = [w for w in wil if w.kode[:2] in settings.KONEKTOR_PROVINSI]
        indeks = indeks_wilayah(wil, transform, shape)
        self.detail["kab"] = len(indeks)
        hari = [awal + timedelta(days=i) for i in range((akhir - awal).days + 1)]
        # arsip potongan yang sudah ada
        ada = {}
        for a in ArsipSumber.objects.filter(konektor=self.kode, tipe__startswith="image/tiff; potongan"):
            ada[a.url] = a.path
        harian, perlu = {}, []
        for d in hari:
            if versi() == "3":
                p = ada.get(URL_V3.format(y=d.year, m=d.month, d=d.day))
            else:
                p = ada.get(URL_COG.format(y=d.year, m=d.month, d=d.day)) or \
                    ada.get(URL_TIF.format(y=d.year, m=d.month, d=d.day))
            if self.opsi.get("paksa"):
                p = None
            if p and os.path.exists(p):
                with rasterio.open(p) as ds:
                    harian[d] = rata_wilayah(ds.read(1), indeks)
                ambil.dari_cache += 1
            else:
                perlu.append(d)
        if self.offline:
            perlu = []
        belum = []
        with ThreadPoolExecutor(max_workers=int(self.opsi.get("paralel", 3))) as ex:
            for d, arr, url, galat in ex.map(lambda d: self._ambil_hari(d, transform, shape, ambil), perlu):
                if arr is None:
                    if galat == "belum tersedia":
                        belum.append(d)
                    else:
                        self.peringatan(f"{d}: {galat}")
                    continue
                ambil.unduhan += 1
                self._simpan_potongan(d, arr, url, transform, ambil)
                harian[d] = rata_wilayah(arr, indeks)
        if belum:
            self.detail["belum_tersedia"] = f"{min(belum)} s.d. {max(belum)} ({len(belum)} hari)"
        if harian:
            self.detail["hari_terakhir"] = max(harian).isoformat()
        sumber = SumberData.objects.get(pk=kode_sumber())
        mg = jumlah_mingguan(harian)
        objek = [DataLingkungan(wilayah_id=kode, tahun=t, minggu=m, sumber=sumber, curah_hujan_mm=v, hari_data=n,
                                is_sintetis=False) for (t, m, kode), (v, n) in mg.items()]
        objek = self.validasi(objek)
        for (t, m, _) in mg:
            self.periode(f"{t}-W{m:02d}")
        DataLingkungan.objects.bulk_create(
            objek, batch_size=2000, update_conflicts=True,
            unique_fields=["wilayah", "tahun", "minggu", "sumber", "is_sintetis"],
            update_fields=["curah_hujan_mm", "hari_data"])
        self.baris = len(objek)
