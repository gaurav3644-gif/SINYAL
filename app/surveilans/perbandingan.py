"""Perbandingan antar-sumber lingkungan pada sel yang sama (kab/kota x minggu ISO): ERA5 vs NASA POWER vs CHIRPS, dan PM2.5
model CAMS vs stasiun OpenAQ. Fungsi murni + pemuat dari DB; dipakai `manage.py bandingkan_lingkungan`.

Metrik (A dibanding B, pada pasangan yang ADA di kedua sumber):
  n, n_wilayah  jumlah pasangan kab-minggu dan kab/kota
  r             korelasi Pearson tingkat nilai (dipengaruhi perbedaan antar-wilayah)
  r_anomali     korelasi setelah nilai tiap kab/kota dikurangi rerata kab/kota itu sendiri -> yang relevan untuk skor,
                karena skor menilai penyimpangan dari baseline wilayahnya sendiri, bukan tingkat mutlak
  rho           korelasi peringkat Spearman (tahan terhadap nilai ekstrem/hujan yang miring)
  bias          rerata (A - B); rasio = rerata A / rerata B; mae, rmse = galat mutlak/kuadrat A terhadap B
Korelasi tinggi dengan bias besar berarti polanya sama tetapi levelnya berbeda: JANGAN mencampur dua sumber dalam satu baseline.
"""
import math
from collections import defaultdict

from .models import DataLingkungan, UdaraMingguan

# (judul, jenis, sumber A, sumber B, indikator / parameter)
PERBANDINGAN = [
    ("Suhu: ERA5 vs NASA POWER", "lingkungan", "open_meteo_era5", "nasa_power", "suhu_rata_c"),
    ("Kelembapan: ERA5 vs NASA POWER", "lingkungan", "open_meteo_era5", "nasa_power", "kelembapan_rh"),
    ("Hujan mingguan: ERA5 vs CHIRPS v3", "lingkungan", "open_meteo_era5", "chirps_v3", "curah_hujan_mm"),
    ("Hujan mingguan: ERA5 vs NASA POWER", "lingkungan", "open_meteo_era5", "nasa_power", "curah_hujan_mm"),
    ("Hujan mingguan: NASA POWER vs CHIRPS v3", "lingkungan", "nasa_power", "chirps_v3", "curah_hujan_mm"),
    ("PM2.5: model CAMS vs stasiun OpenAQ", "udara", "open_meteo_cams", "openaq_pm25", "pm25"),
]


def pearson(x, y):
    n = len(x)
    if n < 3:
        return None
    mx, my = sum(x) / n, sum(y) / n
    sxx = sum((a - mx) ** 2 for a in x)
    syy = sum((b - my) ** 2 for b in y)
    if sxx <= 0 or syy <= 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / math.sqrt(sxx * syy)


def peringkat(v):
    """Peringkat rata-rata untuk nilai kembar."""
    urut = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(urut):
        j = i
        while j + 1 < len(urut) and v[urut[j + 1]] == v[urut[i]]:
            j += 1
        for k in range(i, j + 1):
            r[urut[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def statistik(pasangan):
    """pasangan: [(kunci_wilayah, a, b)] -> dict metrik (None bila terlalu sedikit)."""
    p = [(k, float(a), float(b)) for k, a, b in pasangan if a is not None and b is not None]
    n = len(p)
    out = {"n": n, "n_wilayah": len({k for k, _, _ in p})}
    if n < 3:
        return {**out, "r": None, "r_anomali": None, "rho": None, "bias": None, "rasio": None, "mae": None, "rmse": None}
    a = [x[1] for x in p]
    b = [x[2] for x in p]
    per = defaultdict(list)
    for k, x, y in p:
        per[k].append((x, y))
    ra, rb = [], []
    for v in per.values():
        if len(v) < 2:
            continue
        ma, mb = sum(x for x, _ in v) / len(v), sum(y for _, y in v) / len(v)
        ra += [x - ma for x, _ in v]
        rb += [y - mb for _, y in v]
    sel = [x - y for x, y in zip(a, b)]
    mb_ = sum(b) / n
    return {**out, "r": pearson(a, b), "r_anomali": pearson(ra, rb), "rho": pearson(peringkat(a), peringkat(b)),
            "bias": sum(sel) / n, "rasio": (sum(a) / n) / mb_ if mb_ else None,
            "mae": sum(abs(s) for s in sel) / n, "rmse": math.sqrt(sum(s * s for s in sel) / n)}


def _dalam(kode, provinsi):
    return not provinsi or kode[:2] in provinsi


def muat_lingkungan(sumber, indikator, provinsi=None):
    """{(wilayah, tahun, minggu): nilai} dari DataLingkungan data publik nyata."""
    out = {}
    qs = DataLingkungan.objects.filter(sumber_id=sumber, is_sintetis=False).exclude(**{indikator: None})
    for w, t, m, v in qs.values_list("wilayah_id", "tahun", "minggu", indikator):
        if _dalam(w, provinsi):
            out[(w, t, m)] = v
    return out


def muat_udara(sumber, parameter="pm25", provinsi=None):
    """{(wilayah, tahun, minggu): rerata PM2.5 antar-stasiun sumber itu di kab/kota tersebut}."""
    jml = defaultdict(list)
    qs = UdaraMingguan.objects.filter(stasiun__sumber_id=sumber, parameter=parameter, stasiun__wilayah__isnull=False)
    for w, t, m, v in qs.values_list("stasiun__wilayah_id", "tahun", "minggu", "rerata"):
        if _dalam(w, provinsi):
            jml[(w, t, m)].append(v)
    return {k: sum(v) / len(v) for k, v in jml.items()}


def bandingkan(a, b):
    """a, b: {(wilayah, tahun, minggu): nilai} -> statistik pada irisan kunci."""
    return statistik([(k[0], a[k], b[k]) for k in a.keys() & b.keys()])


def jalankan(daftar=None, provinsi=None):
    """-> [{'judul', 'a', 'b', 'indikator', 'n_a', 'n_b', **statistik}]; perbandingan tanpa irisan tetap dilaporkan (n=0)."""
    hasil = []
    for judul, jenis, sa, sb, ind in daftar or PERBANDINGAN:
        if jenis == "udara":
            da, db = muat_udara(sa, ind, provinsi), muat_udara(sb, ind, provinsi)
        else:
            da, db = muat_lingkungan(sa, ind, provinsi), muat_lingkungan(sb, ind, provinsi)
        hasil.append({"judul": judul, "a": sa, "b": sb, "indikator": ind, "n_a": len(da), "n_b": len(db), **bandingkan(da, db)})
    return hasil
