"""Memuat deret waktu sasaran uji dari SeriKonteks (data publik asli saja) dan menjalankan uji + prakiraan."""
from django.db import transaction

from .. import triangulasi as T
from ..models import Prakiraan, SeriKonteks, UjiPrakiraan
from . import metode as M
from .evaluasi import backtest, horizon_lolos, putusan
from .model import Peramal


def muat_seri(sumber, tingkat, indikator, kode):
    """{ordinal Senin: nilai}. Minggu tanpa nilai atau bernilai negatif (selisih kumulatif yang dikoreksi) dilewati, bukan dianggap nol."""
    qs = SeriKonteks.objects.filter(sumber_id=sumber, tingkat=tingkat, indikator=indikator, kode=kode, is_sintetis=False,
                                    nilai__isnull=False, nilai__gte=0).values_list("tahun", "minggu", "nilai")
    return {T.senin(t, m): float(v) for t, m, v in qs}


def daftar_wilayah(s):
    if s["kode_wilayah"]:
        return [(k, k) for k in s["kode_wilayah"]]
    nama = dict(SeriKonteks.objects.filter(sumber_id=s["sumber"], tingkat=s["tingkat"], indikator=s["indikator"])
                .values_list("kode", "nama").distinct())
    return sorted(nama.items())


def _minggu(o):
    t, m = T.minggu_dari_ordinal(o)
    return f"{t}-W{m:02d}"


@transaction.atomic
def jalankan(kode_sasaran=None, simpan=False, cetak=print):
    """Backtest semua model pada sasaran; bila simpan, ganti UjiPrakiraan dan buat Prakiraan untuk model yang lolos."""
    n_uji = n_lolos = 0
    for s in M.SASARAN:
        if kode_sasaran and s["kode"] != kode_sasaran:
            continue
        for kode, nama in daftar_wilayah(s):
            seri = muat_seri(s["sumber"], s["tingkat"], s["indikator"], kode)
            if not seri:
                continue
            hasil = backtest(seri)
            if simpan:
                UjiPrakiraan.objects.filter(sasaran=s["kode"], kode=kode).delete()
                Prakiraan.objects.filter(sasaran=s["kode"], kode=kode).delete()
            for m in M.METODE:
                r = hasil.get(m["kode"], {"n": 0})
                lolos, alasan = putusan(r, m["kode"])
                n_uji += 1
                n_lolos += lolos
                if r.get("n"):
                    cetak(f"{s['kode']:<18} {kode:<4} {m['kode']:<13} n={r['n']:<4} WIS={r['wis']:.1f} rel={r['wis_relatif'] if r['wis_relatif'] is None else round(r['wis_relatif'], 2)} "
                          f"cakupan80={r['cakupan80']:.0%} vs {r.get('pembanding_terberat')} -> {'LOLOS' if lolos else 'tidak'}: {alasan}")
                if simpan:
                    UjiPrakiraan.objects.create(
                        sasaran=s["kode"], tingkat=s["tingkat"], kode=kode, nama_wilayah=nama, model=m["kode"],
                        versi_protokol=M.VERSI_PROTOKOL, n_pasangan=r.get("n", 0), n_asal=r.get("n_asal", 0),
                        uji_awal=_minggu(r["uji_awal"]) if r.get("n") else "", uji_akhir=_minggu(r["uji_akhir"]) if r.get("n") else "",
                        wis=r.get("wis"), mae=r.get("mae"), cakupan80=r.get("cakupan80"), wis_relatif=r.get("wis_relatif"),
                        pembanding_terberat=r.get("pembanding_terberat") or "",
                        per_horizon={str(h): v for h, v in r.get("per_horizon", {}).items()}, lolos=lolos, alasan=alasan)
                    if lolos:
                        _simpan_prakiraan(s, kode, m["kode"], seri, horizon_lolos(r, m["kode"]))
    return n_uji, n_lolos


def _simpan_prakiraan(s, kode, model, seri, horizon):
    o = max(seri)
    p = Peramal(seri, o)
    t0, m0 = T.minggu_dari_ordinal(o)
    for h in horizon:
        q = p.kuantil(model, h)
        if q is None:
            continue
        ot, om = T.minggu_dari_ordinal(o + 7 * h)
        Prakiraan.objects.create(
            sasaran=s["kode"], tingkat=s["tingkat"], kode=kode, model=model, versi_protokol=M.VERSI_PROTOKOL,
            batas_tahun=t0, batas_minggu=m0, horizon=h, tahun=ot, minggu=om, median=q[0.5], bawah80=q[0.1], atas80=q[0.9],
            bawah50=q[0.25], atas50=q[0.75],
            jejak={"alpha": p.alpha, "n_latih": len(p.kunci), "jendela_galat": M.JENDELA_GALAT, "protokol": M.VERSI_PROTOKOL})
