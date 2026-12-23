"""Data konteks NASIONAL/PROVINSI untuk panel grafik (tidak pernah dipecah ke sel kab/kota)."""
from collections import defaultdict
from datetime import date

from .konektor import KONEKTOR_DARI_SUMBER, LISENSI
from .models import KejadianHewanBulanan, SeriKonteks, TarikanData

SITASI = {
    "who_fluid": "WHO FluID (GISRS), xmart-api-public.who.int — atribusi wajib; bukan endorsement WHO",
    "who_flunet": "WHO FluNet (GISRS), xmart-api-public.who.int — atribusi wajib; bukan endorsement WHO",
    "skdr_pdf": "SKDR Kemenkes, Laporan Mingguan Situasi Terkini Penyakit Infeksi Emerging & Potensial KLB (PDF) — "
                "EKSPERIMENTAL; lisensi tidak dinyatakan, mohon izin tertulis sebelum publikasi",
    "pkh_sitrep": "Sitrep Ditjen PKH Kementan (data iSIKHNAS, diagnosa definitif) — lisensi tidak dinyatakan, "
                  "mohon izin tertulis sebelum publikasi",
    "chirps_v3": "CHIRPS v3.0 harian 0,05° (UCSB Climate Hazards Center) — domain publik; sitasi CHIRPS v3.0 & Funk et al. 2015",
    "chirps": "CHIRPS 2.0 harian 0,05° (UCSB Climate Hazards Center; Funk et al. 2015) — domain publik",
    "nasa_power": "NASA LaRC POWER Project (MERRA-2) — data publik, atribusi diminta",
}


def lag_minggu(tahun, minggu, hari_ini=None):
    hari_ini = hari_ini or date.today()
    return max(0, (hari_ini.toordinal() - date.fromisocalendar(tahun, minggu, 7).toordinal()) // 7)


def info_sumber(kode, tahun=None, minggu=None, label=None):
    t = TarikanData.objects.filter(konektor=KONEKTOR_DARI_SUMBER.get(kode, kode)).exclude(status="berjalan").order_by("-mulai").first()
    out = {"kode": kode, "sitasi": SITASI.get(kode, kode), "lisensi": LISENSI.get(kode, LISENSI.get(KONEKTOR_DARI_SUMBER.get(kode, kode), "")),
           "diambil": t.selesai if t else None}
    if tahun and minggu:
        out["data_terakhir"] = label or f"{tahun}-W{minggu:02d}"
        out["lag"] = lag_minggu(tahun, minggu)
    elif label:
        out["data_terakhir"] = label
    return out


def _seri(qs):
    d = defaultdict(dict)
    for r in qs.values("indikator", "tahun", "minggu", "nilai", "catatan"):
        d[r["indikator"]][(r["tahun"], r["minggu"])] = (r["nilai"], r["catatan"])
    return d


def prakiraan_nasional(sasaran="nasional_sari", amatan_akhir=None, label="SARI"):
    """Prakiraan eksperimental nasional untuk grafik. Hanya bila modelnya lolos uji DAN prakiraan itu dibuat dari data sampai
    minggu amatan terakhir yang ada sekarang (prakiraan basi disembunyikan, bukan ditampilkan). Bila beberapa model lolos,
    dipakai yang WIS ujinya terkecil (aturan tetap, tercatat di protokol)."""
    from .models import Prakiraan, UjiPrakiraan
    from .prakiraan import metode as PM
    uji = UjiPrakiraan.objects.filter(sasaran=sasaran, kode="IDN", lolos=True).order_by("wis").first()
    if uji is None:
        return None
    baris = list(Prakiraan.objects.filter(sasaran=sasaran, kode="IDN", model=uji.model).order_by("-batas_tahun", "-batas_minggu", "horizon"))
    if not baris:
        return None
    t0, m0 = baris[0].batas_tahun, baris[0].batas_minggu
    baris = [r for r in baris if (r.batas_tahun, r.batas_minggu) == (t0, m0)]
    if amatan_akhir is not None and amatan_akhir != (t0, m0):
        return None
    iso = lambda r: date.fromisocalendar(r.tahun, r.minggu, 1).isoformat()  # noqa: E731
    return {"target": label, "model": baris[0].model, "horizon": [r.horizon for r in baris], "nama": PM.metode(baris[0].model)["nama"], "batas": f"{t0}-W{m0:02d}",
            "asal": date.fromisocalendar(t0, m0, 1).isoformat(), "dibuat": baris[0].dibuat.isoformat(),
            "versi": baris[0].versi_protokol, "wis_relatif": uji.wis_relatif, "cakupan80": uji.cakupan80,
            "x": [iso(r) for r in baris], "median": [round(r.median, 1) for r in baris],
            "b80": [round(r.bawah80, 1) for r in baris], "a80": [round(r.atas80, 1) for r in baris],
            "b50": [round(r.bawah50, 1) for r in baris], "a50": [round(r.atas50, 1) for r in baris]}


def panel_nasional(n_minggu=156):
    """Data grafik konteks nasional: ILI/SARI (FluID) + positivitas influenza (FluNet)."""
    qs = SeriKonteks.objects.filter(tingkat="nasional", kode="IDN", is_sintetis=False,
                                    indikator__in=["ili_kasus", "ili_kunjungan", "sari_kasus", "sari_rawat_inap",
                                                   "flu_positif", "flu_diperiksa", "flu_h5", "rsv_positif"])
    d = _seri(qs)
    if not d:
        return None
    semua = sorted(set().union(*[set(v) for v in d.values()]))[-n_minggu:]
    v = lambda ind, k: (d.get(ind, {}).get(k) or (None,))[0]  # noqa: E731
    x, ili, sari, ili_pct, sari_pct, pos, diperiksa, h5 = [], [], [], [], [], [], [], []
    for k in semua:
        x.append(date.fromisocalendar(k[0], k[1], 1).isoformat())
        ili.append(v("ili_kasus", k))
        sari.append(v("sari_kasus", k))
        ik, iv = v("ili_kasus", k), v("ili_kunjungan", k)
        ili_pct.append(round(100 * ik / iv, 2) if ik is not None and iv else None)
        sk, sv = v("sari_kasus", k), v("sari_rawat_inap", k)
        sari_pct.append(round(100 * sk / sv, 2) if sk is not None and sv else None)
        fp, fd = v("flu_positif", k), v("flu_diperiksa", k)
        pos.append(round(100 * fp / fd, 1) if fp is not None and fd and fd >= 10 else None)
        diperiksa.append(fd)
        h5.append(v("flu_h5", k))

    def akhir(ind):
        ks = [k for k, (nv, _) in d.get(ind, {}).items() if nv is not None]
        return max(ks) if ks else None
    a_fid, a_fnt = akhir("ili_kasus") or akhir("sari_kasus"), akhir("flu_diperiksa")
    sumber = []
    if a_fid:
        sumber.append(info_sumber("who_fluid", *a_fid))
    if a_fnt:
        sumber.append(info_sumber("who_flunet", *a_fnt))
    total_h5 = sum(x for x in h5 if x)
    hasil = {"x": x, "ili": ili, "sari": sari, "ili_pct": ili_pct, "sari_pct": sari_pct, "flu_pos": pos,
            "diperiksa": diperiksa, "h5_total": total_h5, "sumber": sumber,
            "terakhir": {"fluid": f"{a_fid[0]}-W{a_fid[1]:02d}" if a_fid else None,
                         "flunet": f"{a_fnt[0]}-W{a_fnt[1]:02d}" if a_fnt else None},
            "pos_terakhir": next((p for p in reversed(pos) if p is not None), None),
            "prakiraan": prakiraan_nasional("nasional_sari", akhir("sari_kasus"), "SARI"),
            "prakiraan_ili": prakiraan_nasional("nasional_ili", akhir("ili_kasus"), "ILI")}
    hasil["prakiraan_list"] = [f for f in (hasil["prakiraan_ili"], hasil["prakiraan"]) if f]
    return hasil


def tren_provinsi(kode_prov, n_minggu=80):
    """Tren SKDR provinsi (selisih kumulatif mingguan) untuk ILI & pneumonia."""
    qs = SeriKonteks.objects.filter(sumber_id="skdr_pdf", tingkat="provinsi", kode=kode_prov, is_sintetis=False,
                                    indikator__in=["skdr_ili", "skdr_pneumonia", "skdr_ispa"])
    d = _seri(qs)
    if not d:
        return None
    semua = sorted(set().union(*[set(v) for v in d.values()]))[-n_minggu:]
    out = {"x": [date.fromisocalendar(t, m, 1).isoformat() for t, m in semua], "seri": {}, "catatan": []}
    for ind in ("skdr_ili", "skdr_pneumonia", "skdr_ispa"):
        out["seri"][ind] = [(d.get(ind, {}).get(k) or (None,))[0] for k in semua]
    for k in semua:
        c = (d.get("skdr_ili", {}).get(k) or (None, ""))[1]
        if c and (c.startswith("selisih negatif") or c.startswith("celah")):
            out["catatan"].append(f"{k[0]}-W{k[1]:02d}: {c}")
    ak = semua[-1]
    out["sumber"] = [info_sumber("skdr_pdf", *ak)]
    out["nama"] = qs.first().nama
    return out


def kejadian_hewan(wilayah, tetangga_kode):
    """Kejadian bulanan Sitrep PKH untuk kab ini & tetangganya (data publik asli)."""
    qs = KejadianHewanBulanan.objects.filter(is_sintetis=False, wilayah_id__in=[wilayah.kode] + list(tetangga_kode)) \
        .select_related("wilayah").order_by("-tahun", "-bulan", "penyakit")
    return list(qs)
