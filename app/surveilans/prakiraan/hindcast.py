"""Uji retrospektif per minggu (hindcast): apa yang AKAN diprakirakan model h minggu sebelumnya, dibandingkan dengan yang terjadi.

Untuk tiap minggu asal, model hanya membaca amatan sampai minggu itu (Peramal membatasi sendiri), termasuk saat memilih parameter dan
membentuk interval. Yang TIDAK bisa ditiru: angka yang dipakai adalah angka akhir setelah revisi dan laporan terlambat, bukan angka yang
tersedia pada minggu itu, sehingga akurasi di lapangan kemungkinan lebih rendah daripada di sini. Ini bukan nowcasting.
"""
from . import metode as M
from .evaluasi import wis
from .model import Peramal

PEMBANDING = ("naif", "musiman_naif")


def deret_hindcast(seri, model, horizon):
    """[{'o': ordinal Senin minggu sasaran, 'y', 'median', 'b80', 'a80', 'b50', 'a50', 'pembanding': {kode: wis}, 'wis'}] urut waktu.

    Memakai setiap minggu asal yang bisa menghasilkan prakiraan dan amatan sasarannya sudah ada."""
    cache, hasil = {}, []
    for asal in sorted(seri):
        sasaran = asal + 7 * horizon
        y = seri.get(sasaran)
        if y is None:
            continue
        p = Peramal(seri, asal, cache)
        q = p.kuantil(model, horizon)
        if q is None:
            continue
        banding = {}
        for b in PEMBANDING:
            qb = p.kuantil(b, horizon)
            if qb is not None:
                banding[b] = wis(qb, y)
        hasil.append({"o": sasaran, "y": y, "median": q[0.5], "b80": q[0.1], "a80": q[0.9], "b50": q[0.25], "a50": q[0.75],
                      "wis": wis(q, y), "pembanding": banding})
    return hasil


def ringkas(baris):
    """Ukuran akurasi pada sekumpulan minggu; None bila kosong.

    mae = rata-rata selisih mutlak (kasus); mae_persen = mae dibagi rata-rata kejadian; bias = rata-rata (prakiraan - kejadian);
    cakupan80/50 = bagian minggu yang kejadiannya di dalam interval; wis_relatif = WIS model / WIS pembanding terberat pada minggu yang sama."""
    n = len(baris)
    if not n:
        return None
    mae = sum(abs(b["median"] - b["y"]) for b in baris) / n
    rata = sum(b["y"] for b in baris) / n
    rasio = {}
    for kode in PEMBANDING:
        cocok = [b for b in baris if kode in b["pembanding"]]
        penyebut = sum(b["pembanding"][kode] for b in cocok)
        if cocok and penyebut > 0:
            rasio[kode] = sum(b["wis"] for b in cocok) / penyebut
    terberat = max(rasio, key=rasio.get) if rasio else None
    return {"n": n, "mae": round(mae, 1), "mae_persen": round(100 * mae / rata, 1) if rata else None,
            "bias": round(sum(b["median"] - b["y"] for b in baris) / n, 1),
            "cakupan80": round(100 * sum(b["b80"] <= b["y"] <= b["a80"] for b in baris) / n),
            "cakupan50": round(100 * sum(b["b50"] <= b["y"] <= b["a50"] for b in baris) / n),
            "wis_relatif": round(rasio[terberat], 2) if terberat else None,
            "pembanding": M.metode(terberat)["nama"] if terberat else None}
