"""NASA FIRMS: titik panas kebakaran (VIIRS NOAA-21, data hampir waktu nyata) -> jumlah per kab/kota per minggu ISO.

KONTEKS lingkungan (asap, kualitas udara, ISPA): tidak ikut skor.

Kunci: MAP_KEY gratis dari https://firms.modaps.eosdis.nasa.gov/api/map_key/ , diisi lewat variabel lingkungan
FIRMS_MAP_KEY (atau berkas .env lokal). Kunci TIDAK PERNAH disimpan di kode, arsip, pesan galat, atau log: semua
teks yang berasal dari permintaan disamarkan sebelum dicatat.

Cara kerja:
- API area: /api/area/csv/{MAP_KEY}/{SUMBER}/{barat,selatan,timur,utara}/{HARI}/{TANGGAL}; TANGGAL = tanggal mulai,
  HARI maksimal 5. Satu kotak untuk seluruh Indonesia, per potongan 5 hari.
- Deteksi berkepercayaan rendah ("l") dibuang. Tiap titik dimasukkan ke kab/kota yang poligonnya memuatnya
  (titik di laut atau di luar kab/kota dihitung terpisah dan tidak disimpan).
- Hanya minggu ISO lengkap (Senin sampai Minggu) sampai kemarin. Dua minggu terakhir selalu diambil ulang karena data
  hampir waktu nyata (NRT) dapat direvisi.
- Minggu yang sudah ditarik dicatat di PeriodeLaporan: tidak ada baris untuk sebuah kab/kota berarti nol titik.
Pengakuan (acknowledgement) FIRMS wajib dicantumkan; lihat LISENSI_FIRMS.
"""
import csv
import io
import time
from collections import defaultdict
from datetime import date, timedelta

import requests
from django.conf import settings

from ..models import PeriodeLaporan, SumberData, TitikPanasMingguan, Wilayah
from .dasar import GagalAmbil, Konektor

HOST = "firms.modaps.eosdis.nasa.gov"
URL = "https://" + HOST + "/api/area/csv/{key}/{sumber}/{bbox}/{hari}/{tanggal}"
SUMBER_FIRMS = "VIIRS_NOAA21_NRT"
BBOX = "95,-11.1,141.1,6.1"          # barat, selatan, timur, utara (Indonesia)
MAKS_HARI = 5
SEL = 0.25                            # ukuran sel indeks ruang (derajat)
LISENSI_FIRMS = ("NASA FIRMS (LANCE), data terbuka. Pengakuan: \"We acknowledge the use of data and/or imagery from NASA's "
                 "Fire Information for Resource Management System (FIRMS) (https://earthdata.nasa.gov/firms), part of "
                 "NASA's Earth Science Data and Information System (ESDIS).\" VIIRS NOAA-21 NRT; konteks, tidak ikut skor.")


# ------------------------------------------------------------------ geometri murni (mudah diuji)
def _cincin_luar_dalam(geom):
    """Daftar poligon: tiap poligon = [cincin_luar, lubang...] dengan titik (x, y)."""
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    return list(geom["coordinates"])       # MultiPolygon


def _dalam_cincin(x, y, cincin):
    masuk = False
    n = len(cincin)
    j = n - 1
    for i in range(n):
        xi, yi = cincin[i][0], cincin[i][1]
        xj, yj = cincin[j][0], cincin[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            masuk = not masuk
        j = i
    return masuk


def dalam_poligon(x, y, poligon):
    """poligon = [luar, lubang1, ...]; titik di lubang tidak dihitung."""
    if not _dalam_cincin(x, y, poligon[0]):
        return False
    return not any(_dalam_cincin(x, y, l) for l in poligon[1:])


class Indeks:
    """Indeks ruang sederhana: sel SEL x SEL derajat -> kab/kota yang kotak batasnya menyentuh sel itu."""

    def __init__(self, geoms):
        self.poligon = {}
        self.sel = defaultdict(list)
        for kode, g in geoms.items():
            polis = _cincin_luar_dalam(g)
            xs = [p[0] for pl in polis for p in pl[0]]
            ys = [p[1] for pl in polis for p in pl[0]]
            self.poligon[kode] = polis
            for cx in range(int(min(xs) // SEL), int(max(xs) // SEL) + 1):
                for cy in range(int(min(ys) // SEL), int(max(ys) // SEL) + 1):
                    self.sel[(cx, cy)].append(kode)

    def cari(self, lon, lat):
        for kode in self.sel.get((int(lon // SEL), int(lat // SEL)), ()):
            if any(dalam_poligon(lon, lat, pl) for pl in self.poligon[kode]):
                return kode
        return None


def baca_csv(teks):
    """-> daftar dict titik. Menolak teks yang bukan CSV FIRMS."""
    if not teks.lstrip().startswith("latitude"):
        raise GagalAmbil("Respons bukan CSV FIRMS")
    return list(csv.DictReader(io.StringIO(teks)))


def agregasi_mingguan(titik, indeks):
    """-> ({(tahun, minggu, kode): [jumlah, frp]}, {(tahun, minggu): {"total": n, "luar": n, "rendah": n}})"""
    per, info = defaultdict(lambda: [0, 0.0]), defaultdict(lambda: {"total": 0, "luar": 0, "rendah": 0})
    for t in titik:
        try:
            d = date.fromisoformat(t["acq_date"])
            lon, lat = float(t["longitude"]), float(t["latitude"])
        except (KeyError, ValueError):
            continue
        tahun, minggu, _ = d.isocalendar()
        i = info[(tahun, minggu)]
        if (t.get("confidence") or "").strip().lower() in ("l", "low"):
            i["rendah"] += 1
            continue
        i["total"] += 1
        kode = indeks.cari(lon, lat)
        if kode is None:
            i["luar"] += 1
            continue
        try:
            frp = float(t.get("frp") or 0)
        except ValueError:
            frp = 0.0
        a = per[(tahun, minggu, kode)]
        a[0] += 1
        a[1] += frp
    return per, info


class Firms(Konektor):
    kode = "firms"
    nama = "NASA FIRMS: titik panas kebakaran (konteks, tidak ikut skor)"
    sumber_data = "firms_viirs"
    tingkat = "kabupaten"
    resolusi = "harian -> mingguan"
    url_info = "https://firms.modaps.eosdis.nasa.gov/"
    lisensi = LISENSI_FIRMS

    def _aman(self, teks):
        """Samarkan kunci pada teks apa pun sebelum dicatat."""
        k = settings.FIRMS_MAP_KEY
        return str(teks).replace(k, "***") if k else str(teks)

    def _csv(self, ambil, tanggal, hari):
        kunci = settings.FIRMS_MAP_KEY
        url = URL.format(key=kunci, sumber=SUMBER_FIRMS, bbox=BBOX, hari=hari, tanggal=tanggal.isoformat())
        url_arsip = URL.format(key="{MAP_KEY}", sumber=SUMBER_FIRMS, bbox=BBOX, hari=hari, tanggal=tanggal.isoformat())
        galat = ""
        for i in range(4):
            ambil._tunggu(HOST)
            try:
                r = ambil.sesi.get(url, timeout=120)
            except requests.RequestException as e:
                galat = f"{type(e).__name__}: {self._aman(e)}"
            else:
                if r.status_code == 200 and r.text.lstrip().startswith("latitude"):
                    ambil.unduhan += 1
                    ambil._arsipkan(url_arsip, r.content, "text/csv")
                    return r.text
                galat = f"HTTP {r.status_code}: {self._aman(r.text[:100])}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break
            time.sleep(min(60, 4 * 2 ** i))
        raise GagalAmbil(f"FIRMS {tanggal} ({hari} hari): {galat}") from None

    def tarik(self, ambil):
        if not settings.FIRMS_MAP_KEY:
            self.peringatan("FIRMS_MAP_KEY belum diisi: konektor titik panas dilewati. Daftar kunci gratis di "
                            "https://firms.modaps.eosdis.nasa.gov/api/map_key/ lalu isi FIRMS_MAP_KEY di .env.")
            return
        if self.offline:
            self.peringatan("FIRMS tidak punya mode offline (data harus diambil dari API): dilewati.")
            return
        sumber = SumberData.objects.get(pk=self.sumber_data)
        kemarin = date.today() - timedelta(days=1)
        if self.opsi.get("akhir"):
            kemarin = min(kemarin, self.opsi["akhir"])
        if self.sejak:
            awal = date.fromisocalendar(self.sejak[0], self.sejak[1], 1)
        else:
            awal = kemarin - timedelta(weeks=int(settings.FIRMS_MINGGU_AWAL))
            awal = awal - timedelta(days=awal.weekday())
        # minggu ISO lengkap: Senin..Minggu <= kemarin
        minggu_siap, d = [], awal
        while d + timedelta(days=6) <= kemarin:
            minggu_siap.append(d)
            d += timedelta(days=7)
        ada = set(PeriodeLaporan.objects.filter(sumber=sumber).values_list("tahun", "minggu"))
        batas_ulang = set(minggu_siap[-2:])      # NRT dapat direvisi: dua minggu terakhir selalu diambil ulang
        perlu = [s for s in minggu_siap if self.opsi.get("paksa") or s in batas_ulang or s.isocalendar()[:2] not in ada]
        self.detail["minggu_diambil"] = len(perlu)
        if not perlu:
            self.detail["catatan"] = "Tidak ada minggu lengkap yang perlu diambil."
            return
        geoms = {w.kode: w.geojson for w in Wilayah.objects.all()}
        indeks = Indeks(geoms)
        total_disimpan = luar = rendah = 0
        for senin in perlu:
            titik = []
            for mulai in range(0, 7, MAKS_HARI):
                hari = min(MAKS_HARI, 7 - mulai)
                titik += baca_csv(self._csv(ambil, senin + timedelta(days=mulai), hari))
            per, info = agregasi_mingguan(titik, indeks)
            t, m, _ = senin.isocalendar()
            tm = info.get((t, m), {"total": 0, "luar": 0, "rendah": 0})
            TitikPanasMingguan.objects.filter(sumber=sumber, tahun=t, minggu=m).delete()
            objek = [TitikPanasMingguan(wilayah_id=kode, tahun=a, minggu=b, jumlah=v[0], frp_total=round(v[1], 1), sumber=sumber)
                     for (a, b, kode), v in per.items() if (a, b) == (t, m)]
            TitikPanasMingguan.objects.bulk_create(objek, batch_size=500)
            PeriodeLaporan.objects.update_or_create(
                sumber=sumber, penyakit="", tahun=t, bulan=None, minggu=m,
                defaults={"jumlah_baris": len(objek), "ringkasan": {"titik": tm["total"], "luar_wilayah": tm["luar"],
                                                                       "rendah_dibuang": tm["rendah"]}})
            self.periode(f"{t}-W{m:02d}")
            total_disimpan += sum(o.jumlah for o in objek)
            luar += tm["luar"]
            rendah += tm["rendah"]
            self.baris += len(objek)
        self.detail.update({"titik_disimpan": total_disimpan, "di_luar_kab_kota": luar, "rendah_dibuang": rendah,
                            "sumber_satelit": SUMBER_FIRMS})
