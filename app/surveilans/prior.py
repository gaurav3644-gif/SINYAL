"""PRIOR musiman nasional (WHO FluID) untuk baseline manusia (OPSIONAL, MATI secara bawaan).

Masalah: baseline historis lokal butuh >= 2 tahun riwayat; sentinel baru ada sejak Januari 2026, sehingga skor memakai aturan
cadangan "kasus > 1,5 x rata-rata 4 minggu sebelumnya". Aturan itu tidak tahu apakah musim sedang naik atau turun.

Prior: dari seri NASIONAL FluID (sejak 2012; laju = kasus / kunjungan atau rawat inap, agar tahan terhadap perubahan jumlah situs)
dihitung rasio musiman R(minggu) = median lintas tahun dari [nilai minggu itu / rata-rata 4 minggu sebelumnya]. Ambang cadangan menjadi
    ambang = rata-rata 4 minggu lokal x R x 1,5.
Tahun yang terdistorsi (bawaan 2020-2021) dibuang; R dibatasi ke [PRIOR_RASIO_MIN, PRIOR_RASIO_MAKS]; butuh >= PRIOR_MIN_TAHUN tahun.

PERINGATAN (hasil uji nyata 22 Okt 2026, README bagian 6d): pada data FluID Indonesia 2023-2025 prior ini TIDAK memprediksi rasio
mingguan lebih baik daripada tanpa prior (R = 1); korelasinya lemah dan tandanya berubah antar tahun. Perintah `bandingkan_prior`
mengulang uji itu pada data Anda. Nyalakan hanya bila uji tersebut menunjukkan perbaikan pada data Anda.
"""
from datetime import date
from statistics import mean, median

from django.conf import settings

from .models import SeriKonteks

INDIKATOR = {"jumlah_ili": ("ili_kasus", "ili_kunjungan"), "jumlah_sari": ("sari_kasus", "sari_rawat_inap")}


def _par(nama, bawaan):
    return getattr(settings, nama, bawaan)


def senin(t, m):
    return date.fromisocalendar(t, m, 1).toordinal()


def _tahun_minggu(o):
    t, m, _ = date.fromordinal(o).isocalendar()
    return t, m


def seri_nasional(indikator, mode="publik"):
    """{ordinal_senin: laju} dari FluID nasional untuk 'jumlah_ili' atau 'jumlah_sari'. Laju bila penyebut ada, selain itu kasus."""
    kasus, penyebut = INDIKATOR[indikator]
    qs = SeriKonteks.objects.filter(sumber_id="who_fluid", tingkat="nasional", indikator__in=[kasus, penyebut])
    if mode != "gabungan":
        qs = qs.filter(is_sintetis=(mode == "sintetis"))
    d = {}
    for r in qs.values("tahun", "minggu", "indikator", "nilai"):
        try:
            d.setdefault(senin(r["tahun"], r["minggu"]), {})[r["indikator"]] = r["nilai"]
        except ValueError:      # minggu 53 yang tidak ada
            continue
    out = {}
    for o, v in d.items():
        if v.get(kasus) is None:
            continue
        if v.get(penyebut):
            out[o] = v[kasus] / v[penyebut]
        elif penyebut not in v:
            out[o] = v[kasus]
    return out


def rasio_minggu(s, o):
    """nilai[o] / rata-rata nilai 4 minggu sebelumnya (butuh >= 3 dari 4 dan rata-rata > 0), selain itu None."""
    ref = [s.get(o - 7 * k) for k in range(1, 5)]
    ref = [x for x in ref if x is not None]
    if o not in s or len(ref) < 3 or mean(ref) <= 0:
        return None
    return s[o] / mean(ref)


def rasio_prior(s, o, min_tahun=None, kecuali=None, tahun_maks=14, rmin=None, rmaks=None):
    """(R, n_tahun) untuk minggu ISO pada ordinal o, hanya dari tahun SEBELUM tahun o. R None bila tahun < min_tahun."""
    min_tahun = _par("PRIOR_MIN_TAHUN", 3) if min_tahun is None else min_tahun
    kecuali = set(_par("PRIOR_TAHUN_KECUALI", (2020, 2021))) if kecuali is None else set(kecuali)
    rmin = float(_par("PRIOR_RASIO_MIN", 0.5)) if rmin is None else rmin
    rmaks = float(_par("PRIOR_RASIO_MAKS", 2.0)) if rmaks is None else rmaks
    t, m = _tahun_minggu(o)
    rs = []
    for y in range(t - tahun_maks, t):
        if y in kecuali:
            continue
        mm = m
        oy = None
        while mm > 0:
            try:
                oy = senin(y, mm)
                break
            except ValueError:
                mm -= 1
        r = rasio_minggu(s, oy) if oy is not None else None
        if r is not None:
            rs.append(r)
    if len(rs) < min_tahun:
        return None, len(rs)
    return max(rmin, min(rmaks, median(rs))), len(rs)


def bangun_prior(mode="publik"):
    """{'jumlah_ili': fn(o) -> (R, n), 'jumlah_sari': fn}. Fungsi di-cache per minggu (R tidak bergantung pada wilayah).
    Indikator tanpa seri nasional dilewati (tidak ada prior untuknya)."""
    out = {}
    for ind in INDIKATOR:
        s = seri_nasional(ind, mode)
        if not s:
            continue
        cache = {}

        def fn(o, s=s, cache=cache):
            if o not in cache:
                cache[o] = rasio_prior(s, o)
            return cache[o]
        out[ind] = fn
    return out


def backtest(s, tahun_uji, **kw):
    """Uji LUAR-SAMPEL untuk satu tahun: prior hanya dari tahun sebelum tahun_uji vs tanpa prior (R = 1).
    -> {'n', 'mae_naif', 'mae_prior', 'korelasi'} atau None bila tidak ada minggu yang bisa dinilai."""
    awal = senin(tahun_uji, 1)
    s_lalu = {k: v for k, v in s.items() if k < awal}
    naif, prior, pred, obs = [], [], [], []
    for o in sorted(k for k in s if _tahun_minggu(k)[0] == tahun_uji):
        r_obs = rasio_minggu(s, o)
        if r_obs is None:
            continue
        r_pri, _ = rasio_prior(s_lalu, o, **kw)
        if r_pri is None:
            continue
        naif.append(abs(r_obs - 1))
        prior.append(abs(r_obs - r_pri))
        pred.append(r_pri)
        obs.append(r_obs)
    if not naif:
        return None
    mp, mo = mean(pred), mean(obs)
    sp = sum((a - mp) ** 2 for a in pred) ** 0.5
    so = sum((b - mo) ** 2 for b in obs) ** 0.5
    korel = sum((a - mp) * (b - mo) for a, b in zip(pred, obs)) / (sp * so) if sp and so else None
    return {"n": len(naif), "mae_naif": mean(naif), "mae_prior": mean(prior), "korelasi": korel}
