"""NASA POWER (MERRA-2, ~0,5° x 0,625°) — suhu udara 2 m & kelembapan relatif harian, di titik representatif
setiap kab/kota, diagregasi menjadi rata-rata mingguan ISO (hanya minggu dengan >= 5 hari berdata).

Titik kab/kota yang jatuh di sel grid POWER yang sama digabung menjadi satu permintaan (hemat & sopan).
Catatan: resolusi grid kasar; nilai kota kecil = nilai sel grid sekitarnya, bukan pengukuran stasiun.
HUJAN DARI POWER (opsional, NASA_POWER_HUJAN=1; bawaan MATI — sumber hujan utama = CHIRPS):
  Temuan versi laptop (A, Okt 2026): POWER menyambung hari terbaru dengan sumber NRT "GEOSIT". Bila satu respons
  memuat GEOSIT (header.sources), SEMUA nilai PRECTOTCORR di respons itu (termasuk hari MERRA-2) tampil 24x lipat
  (0,02 -> 0,48 mm; 13,53 -> 324,72). Suhu (T2M) tidak terpengaruh. Penanganan (diporting dari A):
    * suhu/RH diambil dari rentang penuh;
    * hujan hanya dari rentang MURNI MERRA-2: hari terakhir yang aman dicari sekali per tarikan dengan pencarian
      biner, lalu hujan diminta ulang sampai hari itu saja; hujan dari respons ber-GEOSIT TIDAK PERNAH dipakai.
  Pembanding (A): hujan POWER berkorelasi 0,78 dengan CHIRPS, tetapi levelnya ~56% CHIRPS -> jangan dicampur
  dengan CHIRPS dalam satu baseline (disimpan di sumber 'nasa_power', terpisah dari 'chirps_v3').
Lisensi: data NASA bersifat publik; atribusi diminta: "Data were obtained from the NASA Langley Research Center
(LaRC) POWER Project funded through the NASA Earth Science/Applied Science Program."
"""
import json
from collections import defaultdict
from datetime import date, timedelta

from django.conf import settings

from ..models import DataLingkungan, SumberData, Wilayah
from .dasar import Konektor

URL = "https://power.larc.nasa.gov/api/temporal/daily/point"
ATRIBUSI_POWER = ("Data were obtained from the NASA Langley Research Center (LaRC) POWER Project funded through "
                  "the NASA Earth Science/Applied Science Program. Data publik; atribusi diminta.")
AWAL_DEFAULT = date(2020, 1, 1)   # riwayat untuk baseline musiman suhu
MIN_HARI = 5


def sel_grid(lat, lon):
    return (round(lat / 0.5), round(lon / 0.625))


GEOSIT = "GEOSIT"
PAR_HUJAN = ("PRECTOTCORR", "PRECTOT")


def sumber_respons(isi):
    """Nama sumber data di header respons POWER, mis. {'MERRA2', 'GEOSIT'}."""
    return set(json.loads(isi).get("header", {}).get("sources", []) or [])


def parse_power(isi, buang_hujan_geosit=True):
    """-> {date: {'T2M': v, 'RH2M': v, ['PRECTOTCORR': v]}} (nilai -999 dibuang).

    Pengaman: bila respons memuat GEOSIT, parameter hujan DIBUANG seluruhnya (nilai x24, lihat docstring modul).
    """
    d = json.loads(isi)
    if buang_hujan_geosit and GEOSIT in set(d.get("header", {}).get("sources", []) or []):
        d["properties"]["parameter"] = {k: v for k, v in d["properties"]["parameter"].items() if k not in PAR_HUJAN}
    par = d["properties"]["parameter"]
    hasil = defaultdict(dict)
    for p, seri in par.items():
        for k, v in seri.items():
            if v is None or v <= -998:
                continue
            hasil[date(int(k[:4]), int(k[4:6]), int(k[6:8]))][p] = v
    return dict(hasil)


def batas_hujan_aman(minta, mulai, akhir):
    """Hari terakhir (mulai-1 .. akhir) sehingga respons mulai..hari itu TANPA GEOSIT (pencarian biner, dari A).
    `minta(mulai, akhir)` -> bytes respons. `akhir` diketahui memuat GEOSIT. Hasil < mulai = tidak ada hari aman."""
    lo, hi = mulai - timedelta(days=1), akhir
    while (hi - lo).days > 1:
        mid = lo + (hi - lo) // 2
        if GEOSIT in sumber_respons(minta(mulai, mid)):
            hi = mid
        else:
            lo = mid
    return lo


def mingguan(harian):
    """{date: {..}} -> {(tahun, minggu): {'suhu': mean, 'rh': mean, 'hujan': jumlah 7 hari|None, 'hari': n}}."""
    kel = defaultdict(lambda: {"T2M": [], "RH2M": [], "PRECTOTCORR": []})
    for d, v in harian.items():
        t, m, _ = d.isocalendar()
        for p in ("T2M", "RH2M", "PRECTOTCORR"):
            if p in v:
                kel[(t, m)][p].append(v[p])
    out = {}
    for k, v in kel.items():
        n = len(v["T2M"])
        if n >= MIN_HARI:
            out[k] = {"suhu": round(sum(v["T2M"]) / n, 2),
                      "rh": round(sum(v["RH2M"]) / len(v["RH2M"]), 1) if len(v["RH2M"]) >= MIN_HARI else None,
                      # hujan mingguan hanya bila 7 hari lengkap (jumlah, bukan rata-rata; tidak diisi nol)
                      "hujan": round(sum(v["PRECTOTCORR"]), 2) if len(v["PRECTOTCORR"]) == 7 else None,
                      "hari": n}
    return out


class NasaPower(Konektor):
    kode = "nasa_power"
    nama = "NASA POWER — suhu & kelembapan (titik kab/kota)"
    sumber_data = "nasa_power"
    tingkat = "kabupaten"
    resolusi = "harian -> mingguan"
    url_info = "https://power.larc.nasa.gov/"
    lisensi = ATRIBUSI_POWER

    def tarik(self, ambil):
        awal = AWAL_DEFAULT
        if self.sejak:
            awal = date.fromisocalendar(self.sejak[0], self.sejak[1], 1)
        akhir = date.today() - timedelta(days=1)
        wil = Wilayah.objects.exclude(titik_lat=None)
        if settings.KONEKTOR_PROVINSI:
            wil = [w for w in wil if w.kode[:2] in settings.KONEKTOR_PROVINSI]
        if self.opsi.get("wilayah"):
            wil = [w for w in wil if w.kode in self.opsi["wilayah"]]
        grup = defaultdict(list)
        for w in wil:
            grup[sel_grid(w.titik_lat, w.titik_lon)].append(w)
        self.detail["kab"] = len(wil)
        self.detail["sel_grid"] = len(grup)
        sumber = SumberData.objects.get(pk=self.sumber_data)
        hujan = bool(self.opsi.get("hujan", settings.NASA_POWER_HUJAN))
        self.detail["hujan_power"] = hujan
        batas_hujan = None   # dihitung sekali per tarikan (tidak tergantung titik)
        for i, (sel, anggota) in enumerate(sorted(grup.items())):
            w0 = anggota[0]
            params = {"parameters": "T2M,RH2M" + (",PRECTOTCORR" if hujan else ""), "community": "AG", "latitude": round(w0.titik_lat, 4),
                      "longitude": round(w0.titik_lon, 4), "start": awal.strftime("%Y%m%d"),
                      "end": akhir.strftime("%Y%m%d"), "format": "JSON", "time-standard": "LST"}
            try:
                isi, _ = ambil.ambil(URL, params=params, timeout=120)
                harian = parse_power(isi)   # hujan dari respons ber-GEOSIT otomatis dibuang
                if hujan and GEOSIT in sumber_respons(isi):
                    def minta(a, b, params=params):
                        return ambil.ambil(URL, params={**params, "parameters": "PRECTOTCORR",
                                                        "start": a.strftime("%Y%m%d"), "end": b.strftime("%Y%m%d")},
                                           timeout=120)[0]
                    if batas_hujan is None:
                        batas_hujan = batas_hujan_aman(minta, awal, akhir)
                        self.detail["hujan_hingga"] = batas_hujan.isoformat()
                    if batas_hujan >= awal:
                        for d, v in parse_power(minta(awal, batas_hujan)).items():
                            if "PRECTOTCORR" in v:
                                harian.setdefault(d, {})["PRECTOTCORR"] = v["PRECTOTCORR"]
                mg = mingguan(harian)
            except Exception as e:
                self.peringatan(f"sel {sel} ({', '.join(w.kode for w in anggota)}): {e}")
                continue
            objek = []
            for w in anggota:
                for (t, m), v in mg.items():
                    objek.append(DataLingkungan(wilayah=w, tahun=t, minggu=m, sumber=sumber, suhu_rata_c=v["suhu"],
                                                kelembapan_rh=v["rh"], hari_data=v["hari"], is_sintetis=False,
                                                curah_hujan_mm=v["hujan"] if hujan else None))
                    self.periode(f"{t}-W{m:02d}")
            objek = self.validasi(objek)
            DataLingkungan.objects.bulk_create(
                objek, batch_size=2000, update_conflicts=True,
                unique_fields=["wilayah", "tahun", "minggu", "sumber", "is_sintetis"],
                update_fields=["suhu_rata_c", "kelembapan_rh", "hari_data"] + (["curah_hujan_mm"] if hujan else []))
            self.baris += len(objek)
