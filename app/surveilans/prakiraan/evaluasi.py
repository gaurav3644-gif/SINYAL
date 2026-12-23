"""Penilaian prakiraan: skor interval tertimbang (WIS), cakupan, dan backtest dengan asal bergulir."""
from collections import defaultdict

from . import metode as M
from .model import Peramal


def skor_interval(l, u, y, alpha):
    return (u - l) + (2 / alpha) * max(0.0, l - y) + (2 / alpha) * max(0.0, y - u)


def wis(q, y):
    """Weighted interval score (Bracher dkk., 2021) untuk median dan interval 80% serta 50%; makin kecil makin baik."""
    med = q[0.5]
    k = 2
    total = 0.5 * abs(y - med) + (0.2 / 2) * skor_interval(q[0.1], q[0.9], y, 0.2) + (0.5 / 2) * skor_interval(q[0.25], q[0.75], y, 0.5)
    return total / (k + 0.5)


def dalam80(q, y):
    return q[0.1] <= y <= q[0.9]


def _relatif(c, catatan, model, saring):
    """WIS model / WIS pembanding pada pasangan (asal, horizon) yang sama, terhadap pembanding TERBERAT (rasio terbesar).

    Model pembanding sendiri: dibandingkan dengan pembanding lain; rasio terhadap dirinya tidak dihitung."""
    rasio = {}
    for b in M.METODE:
        if b["peran"] != "pembanding" or b["kode"] == model:
            continue
        nb = catatan.get(b["kode"], {})
        cocok = [(c[k][0], nb[k][0]) for k in c if k in nb and saring(k)]
        if cocok and sum(y for _, y in cocok) > 0:
            rasio[b["kode"]] = sum(x for x, _ in cocok) / sum(y for _, y in cocok)
    if not rasio:
        return None, None
    terberat = max(rasio, key=rasio.get)
    return rasio[terberat], terberat


def backtest(seri, daftar_model=None):
    """Asal bergulir pada UJI_ASAL_TERAKHIR_MINGGU minggu terakhir. Mengembalikan {model: {...ringkasan...}}."""
    daftar_model = daftar_model or [m["kode"] for m in M.METODE]
    kunci = sorted(seri)
    if len(kunci) < M.MIN_RIWAYAT_LATIH + 4:
        return {}
    o_akhir = kunci[-1]
    asal = [o for o in kunci if o >= o_akhir - 7 * M.UJI_ASAL_TERAKHIR_MINGGU][::M.UJI_LANGKAH_MINGGU]
    catatan = defaultdict(dict)       # (model) -> {(asal, h): (wis, galat_abs, dalam80)}
    cache = {}                        # pencocokan regresi dipakai bersama antarasal (hanya bergantung pada data <= t)
    for o in asal:
        if sum(1 for k in kunci if k <= o) < M.MIN_RIWAYAT_LATIH:
            continue
        p = Peramal(seri, o, cache)
        for m in daftar_model:
            for h in M.HORIZON:
                y = seri.get(o + 7 * h)
                if y is None:
                    continue
                q = p.kuantil(m, h)
                if q is not None:
                    catatan[m][(o, h)] = (wis(q, y), abs(y - q[0.5]), dalam80(q, y))
    hasil = {}
    for m in daftar_model:
        c = catatan.get(m, {})
        if not c:
            hasil[m] = {"n": 0}
            continue
        per_h = {}
        for h in M.HORIZON:
            kh = [v for (o, hh), v in c.items() if hh == h]
            if kh:
                rel, _ = _relatif(c, catatan, m, lambda k, h=h: k[1] == h)
                per_h[h] = {"n": len(kh), "wis": sum(v[0] for v in kh) / len(kh), "wis_relatif": rel,
                            "cakupan80": sum(1 for v in kh if v[2]) / len(kh)}
        rel_total, terberat = _relatif(c, catatan, m, lambda k: True)
        hasil[m] = {"pembanding_terberat": terberat, "n": len(c), "n_asal": len({o for o, _ in c}),
                    "wis": sum(v[0] for v in c.values()) / len(c), "mae": sum(v[1] for v in c.values()) / len(c),
                    "cakupan80": sum(1 for v in c.values() if v[2]) / len(c), "wis_relatif": rel_total, "per_horizon": per_h,
                    "uji_awal": min(o for o, _ in c), "uji_akhir": max(o for o, _ in c)}
    return hasil


def _pendek_lolos(ringkasan):
    """(lolos, alasan) untuk kelompok horizon pendek (1-4 minggu), sama seperti protokol sebelumnya."""
    s = M.SYARAT
    if ringkasan.get("n", 0) < s["min_pasangan"]:
        return False, f"data tidak cukup (kurang dari {s['min_pasangan']} pasangan uji)"
    ph = ringkasan.get("per_horizon", {})
    for h in (min(M.HORIZON_PENDEK), max(M.HORIZON_PENDEK)):
        rel = (ph.get(h) or {}).get("wis_relatif")
        if rel is None or rel >= s["wis_relatif_maks"]:
            return False, f"tidak mengalahkan pembanding terberat ({ringkasan.get('pembanding_terberat')}) pada horizon {h} minggu"
    c = ringkasan["cakupan80"]
    if not (s["cakupan80_min"] <= c <= s["cakupan80_maks"]):
        return False, f"cakupan interval 80% ({c:.0%}) di luar {s['cakupan80_min']:.0%}-{s['cakupan80_maks']:.0%}"
    return True, "memenuhi syarat protokol"


def horizon_lolos(ringkasan, model):
    """Daftar horizon (minggu) yang boleh ditampilkan. Kelompok pendek lolos bersama; tiap horizon panjang dinilai sendiri dengan margin lebih ketat."""
    if M.metode(model)["peran"] != "kandidat":
        return []
    s, ph = M.SYARAT, ringkasan.get("per_horizon", {})
    hasil = list(M.HORIZON_PENDEK) if _pendek_lolos(ringkasan)[0] else []
    for h in M.HORIZON_PANJANG:
        d = ph.get(h) or {}
        rel, c = d.get("wis_relatif"), d.get("cakupan80")
        if (d.get("n", 0) >= s["min_pasangan_horizon"] and rel is not None and rel < s["wis_relatif_maks_panjang"]
                and c is not None and s["cakupan80_min"] <= c <= s["cakupan80_maks"]):
            hasil.append(h)
    return hasil


def putusan(ringkasan, model):
    """(lolos, alasan). Lolos bila ada sedikitnya satu horizon yang boleh ditampilkan. Hanya model kandidat yang dapat lolos."""
    if M.metode(model)["peran"] != "kandidat":
        return False, "pembanding (tidak ditampilkan sebagai prakiraan)"
    hs = horizon_lolos(ringkasan, model)
    if hs:
        return True, "memenuhi syarat protokol pada horizon " + ", ".join(str(h) for h in hs) + " minggu"
    return _pendek_lolos(ringkasan) if not _pendek_lolos(ringkasan)[0] else (False, "tidak ada horizon yang lolos")
