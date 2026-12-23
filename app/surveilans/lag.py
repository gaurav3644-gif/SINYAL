"""Perkiraan LAG antara pendorong (lingkungan atau kejadian hewan) dan hasil manusia (ILI/SARI) dengan korelasi silang.

Untuk setiap seri wilayah dihitung korelasi Pearson antara hasil pada minggu t dan pendorong pada minggu t-k
(k = 0..maks_lag), hanya pada minggu yang KEDUANYA ada (minggu tanpa laporan tidak dianggap nol). Hasil per seri
digabung dengan transformasi Fisher berbobot (n - 3).

Batasan yang harus dibaca bersama hasilnya:
  * Korelasi silang bukan bukti sebab-akibat. Musim (hujan/kemarau, tren tahunan) membuat banyak pasangan seri
    berkorelasi di banyak lag; opsi `selisih=True` (selisih minggu ke minggu) mengurangi pengaruh tren/musim, dengan
    harga lebih berisik.
  * Butuh riwayat memadai: bawaan minimal 30 minggu bersama per seri; hasil dari riwayat kurang dari setahun hanya
    indikasi awal.
  * Hitungan kasus ditransformasi log(1 + x) agar lonjakan tidak mendominasi.
"""
from math import atanh, log1p, sqrt, tanh

MIN_MINGGU_BERSAMA = 30


def _pearson(a, b):
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    sa = sum((x - ma) ** 2 for x in a)
    sb = sum((y - mb) ** 2 for y in b)
    if sa == 0 or sb == 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / sqrt(sa * sb)


def korelasi_silang(pendorong, hasil, maks_lag=8, selisih=False, log_hasil=True, min_minggu=MIN_MINGGU_BERSAMA):
    """pendorong, hasil: {ordinal_senin: nilai}. Kembalikan {k: (r, n)} untuk k = 0..maks_lag.

    r = korelasi hasil[t] dengan pendorong[t - 7*k]; n = jumlah minggu berpasangan. Lag dengan n < min_minggu atau
    varians nol dilewati (tidak muncul di hasil)."""
    h = {o: (log1p(v) if log_hasil else v) for o, v in hasil.items() if v is not None}
    p = {o: v for o, v in pendorong.items() if v is not None}
    if selisih:
        h = {o: h[o] - h[o - 7] for o in h if (o - 7) in h}
        p = {o: p[o] - p[o - 7] for o in p if (o - 7) in p}
    out = {}
    for k in range(maks_lag + 1):
        pas = [(h[o], p[o - 7 * k]) for o in h if (o - 7 * k) in p]
        if len(pas) < min_minggu:
            continue
        r = _pearson([a for a, _ in pas], [b for _, b in pas])
        if r is not None:
            out[k] = (r, len(pas))
    return out


def gabung_korelasi(daftar):
    """daftar: list {k: (r, n)} per seri -> {k: {'r': r_gabungan, 'n': total_minggu, 'seri': jumlah_seri, 'ci': (lo, hi)}}.

    Fisher z berbobot (n - 3); selang kepercayaan 95% memperlakukan minggu antar seri sebagai independen, sehingga
    TERLALU SEMPIT bila seri berautokorelasi (hampir selalu): pakai hanya sebagai ukuran relatif."""
    per_k = {}
    for seri in daftar:
        for k, (r, n) in seri.items():
            if n > 3 and abs(r) < 1:
                per_k.setdefault(k, []).append((atanh(r), n - 3, n))
            elif n > 3:                              # r = +/-1: batasi agar atanh tidak tak hingga
                per_k.setdefault(k, []).append((atanh(0.999999 if r > 0 else -0.999999), n - 3, n))
    hasil = {}
    for k, v in per_k.items():
        bobot = sum(w for _, w, _ in v)
        z = sum(zz * w for zz, w, _ in v) / bobot
        se = 1 / sqrt(bobot)
        hasil[k] = {"r": tanh(z), "n": sum(n for _, _, n in v), "seri": len(v),
                    "ci": (tanh(z - 1.96 * se), tanh(z + 1.96 * se))}
    return hasil


def lag_terbaik(gabungan, tanda="positif"):
    """Lag dengan korelasi terbesar. tanda: 'positif' (r terbesar), 'negatif' (r terkecil), 'mutlak' (|r| terbesar).
    None bila tidak ada hasil."""
    if not gabungan:
        return None
    kunci = {"positif": lambda k: gabungan[k]["r"], "negatif": lambda k: -gabungan[k]["r"],
             "mutlak": lambda k: abs(gabungan[k]["r"])}[tanda]
    return max(gabungan, key=kunci)


def seri_biner_hewan(peristiwa_minggu, lapor_minggu):
    """peristiwa_minggu: set ordinal minggu ada kejadian; lapor_minggu: set ordinal minggu ada laporan.
    -> {ordinal: 1.0|0.0} hanya untuk minggu yang MELAPOR (minggu tanpa laporan bukan nol)."""
    return {o: (1.0 if o in peristiwa_minggu else 0.0) for o in lapor_minggu | peristiwa_minggu}
