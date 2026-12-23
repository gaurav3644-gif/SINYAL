"""WorldPop: perkiraan penduduk per kab/kota (grid 1 km, tiap sel = jumlah penduduk, dijumlahkan dalam poligon kab/kota).

PENYEBUT saja: dipakai untuk membaca kasus sebagai laju per 100 ribu penduduk. Bukan angka resmi BPS dan TIDAK ikut skor.

Cara kerja:
- Berkas Indonesia (idn_ppp_2020_1km_Aggregated.tif, ±11 MB) diunduh ke disk (bertahap, bisa dilanjutkan), dicatat di
  ArsipSumber dengan SHA-256, lalu tidak diunduh lagi. Tarikan berikutnya memakai data yang sudah ada kecuali `paksa`.
- Jumlah penduduk = jumlah nilai piksel yang pusatnya di dalam poligon kab/kota (cadangan: piksel yang tersentuh).
  Grid 1 km dan poligon kab/kota yang DISEDERHANAKAN membuat angka bisa berbeda dari statistik resmi; kota yang sempit
  (hanya beberapa sel) paling tidak akurat. Versi 100 m (idn_ppp_2020.tif, ±1 GB) lebih rinci tetapi jauh lebih besar.
- Hanya satu tahun tersedia (2020); angka itu menjadi penyebut untuk tahun-tahun berikutnya (tahun pada tabel tercatat).

Lisensi: WorldPop dirilis dengan Creative Commons Attribution 4.0 (CC BY 4.0): atribusi wajib.
Dependensi opsional: rasterio + numpy (requirements-konektor.txt).
"""
import hashlib
import math
import time
from pathlib import Path

from django.conf import settings

from ..models import ArsipSumber, PendudukWilayah, SumberData, Wilayah
from .dasar import GagalAmbil, Konektor

URL = "https://data.worldpop.org/GIS/Population/Global_2000_2020_1km/2020/IDN/idn_ppp_2020_1km_Aggregated.tif"
NAMA_BERKAS = "idn_ppp_2020_1km_Aggregated.tif"
TAHUN = 2020
LISENSI_WORLDPOP = ("WorldPop (University of Southampton), Creative Commons Attribution 4.0 (CC BY 4.0). Sitasi: WorldPop "
                    "(www.worldpop.org), Indonesia 2020 population count (unadjusted), 1 km aggregated.")
SANITAS_NASIONAL = (200_000_000, 330_000_000)   # jumlah nasional di luar rentang ini = ada yang salah


class _NP:
    """numpy dimuat saat dipakai (dependensi opsional)."""
    def __getattr__(self, nama):
        import numpy
        return getattr(numpy, nama)


np = _NP()


def batas_geometri(geom):
    """(minx, miny, maxx, maxy) dari koordinat GeoJSON (Polygon/MultiPolygon)."""
    xs, ys = [], []

    def jalan(c):
        if c and isinstance(c[0], (int, float)):
            xs.append(c[0])
            ys.append(c[1])
        else:
            for x in c:
                jalan(x)

    jalan(geom["coordinates"])
    return min(xs), min(ys), max(xs), max(ys)


def jumlah_per_wilayah(ds, geoms):
    """{kode: jumlah} penjumlahan nilai piksel dalam tiap poligon. `geoms` = {kode: geometri GeoJSON}.
    Hanya jendela di sekitar poligon yang dibaca (berkas besar tidak dimuat utuh ke memori)."""
    from rasterio.features import geometry_mask
    from rasterio.windows import Window, from_bounds

    hasil = {}
    penuh = Window(0, 0, ds.width, ds.height)
    for kode, g in geoms.items():
        minx, miny, maxx, maxy = batas_geometri(g)
        w0 = from_bounds(minx, miny, maxx, maxy, ds.transform)
        # jendela bilangan bulat yang pasti mencakup poligon, dengan margin satu piksel (tidak memangkas tepi)
        c0, r0 = math.floor(w0.col_off) - 1, math.floor(w0.row_off) - 1
        c1, r1 = math.ceil(w0.col_off + w0.width) + 1, math.ceil(w0.row_off + w0.height) + 1
        try:
            win = Window(c0, r0, c1 - c0, r1 - r0).intersection(penuh)
        except Exception:   # poligon di luar raster
            continue
        if win.width < 1 or win.height < 1:
            continue
        arr = ds.read(1, window=win, masked=True)
        tr = ds.window_transform(win)
        m = geometry_mask([g], out_shape=arr.shape, transform=tr, invert=True)
        if not m.any():
            m = geometry_mask([g], out_shape=arr.shape, transform=tr, invert=True, all_touched=True)
        v = np.ma.filled(arr, 0).astype("float64")[m]
        v = v[np.isfinite(v) & (v > 0)]
        if v.size:
            hasil[kode] = float(v.sum())
    return hasil


class WorldPop(Konektor):
    kode = "worldpop"
    nama = "WorldPop: penduduk 2020 per kab/kota, grid 1 km (penyebut, tidak ikut skor)"
    sumber_data = "worldpop_ppp"
    butuh = ("numpy", "rasterio")
    tingkat = "kabupaten"
    resolusi = "tahunan (2020)"
    url_info = "https://www.worldpop.org/"
    lisensi = LISENSI_WORLDPOP

    def _unduh(self, ambil):
        """Unduh bertahap ke disk (bisa dilanjutkan), kembalikan Path berkas. Memakai arsip bila sudah ada."""
        a = ambil.arsip_terakhir(URL)
        if a:
            ambil.dari_cache += 1
            return Path(a.path)
        if self.offline:
            raise GagalAmbil("Mode offline: belum ada arsip WorldPop. Jalankan sekali dengan internet.")
        akar = Path(settings.MEDIA_ROOT) / "arsip_publik" / "worldpop"
        akar.mkdir(parents=True, exist_ok=True)
        akhir = akar / NAMA_BERKAS
        bagian = akar / (NAMA_BERKAS + ".bagian")
        host = "data.worldpop.org"
        galat = None
        for i in range(4):
            ambil._tunggu(host)
            mulai = bagian.stat().st_size if bagian.exists() else 0
            try:
                kop = {"Range": f"bytes={mulai}-"} if mulai else {}
                with ambil.sesi.get(URL, stream=True, headers=kop, timeout=(30, 120)) as r:
                    if r.status_code == 416:       # sudah lengkap
                        galat = None
                        break
                    if r.status_code not in (200, 206):
                        raise GagalAmbil(f"HTTP {r.status_code}")
                    mode = "ab" if (r.status_code == 206 and mulai) else "wb"
                    with open(bagian, mode) as f:
                        for potong in r.iter_content(1 << 20):
                            f.write(potong)
                galat = None
                break
            except Exception as e:
                galat = f"{type(e).__name__}: {e}"
                time.sleep(min(60, 5 * 2 ** i))
        if galat:
            raise GagalAmbil(f"Unduhan WorldPop gagal setelah 4 percobaan: {galat} (unduhan sebagian disimpan; jalankan ulang untuk melanjutkan)")
        bagian.replace(akhir)
        h = hashlib.sha256()
        with open(akhir, "rb") as f:
            for blok in iter(lambda: f.read(1 << 22), b""):
                h.update(blok)
        ArsipSumber.objects.create(konektor=self.kode, url=URL, sha256=h.hexdigest(), path=str(akhir),
                                   ukuran=akhir.stat().st_size, tipe="image/tiff", tarikan=ambil.tarikan)
        ambil.unduhan += 1
        return akhir

    def tarik(self, ambil):
        import rasterio
        sumber = SumberData.objects.get(pk=self.sumber_data)
        if not self.opsi.get("paksa") and PendudukWilayah.objects.filter(sumber=sumber, tahun=TAHUN).exists():
            self.baris = PendudukWilayah.objects.filter(sumber=sumber, tahun=TAHUN).count()
            self.periode(str(TAHUN))
            self.detail["catatan"] = "Data penduduk sudah ada; tidak diunduh ulang (gunakan --paksa untuk mengulang)."
            return
        path = self._unduh(ambil)
        geoms = {w.kode: w.geojson for w in Wilayah.objects.all()}
        with rasterio.open(path) as ds:
            hasil = jumlah_per_wilayah(ds, geoms)
        if not hasil:
            raise GagalAmbil("Tidak ada kab/kota yang berhasil dijumlahkan dari raster WorldPop.")
        total = sum(hasil.values())
        self.detail["total_nasional"] = round(total)
        self.detail["kab_terhitung"] = len(hasil)
        if not SANITAS_NASIONAL[0] <= total <= SANITAS_NASIONAL[1]:
            raise GagalAmbil(f"Total penduduk {total:,.0f} di luar rentang wajar; data tidak disimpan.")
        for kode in set(geoms) - set(hasil):
            self.peringatan(f"{kode}: tidak ada piksel penduduk di dalam poligon (tidak disimpan)")
        objek = [PendudukWilayah(wilayah_id=k, tahun=TAHUN, sumber=sumber, jumlah=round(v)) for k, v in hasil.items()]
        PendudukWilayah.objects.bulk_create(objek, batch_size=500, update_conflicts=True,
                                            unique_fields=["wilayah", "tahun", "sumber"], update_fields=["jumlah"])
        self.periode(str(TAHUN))
        self.baris = len(objek)
