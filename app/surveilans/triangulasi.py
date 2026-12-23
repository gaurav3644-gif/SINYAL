"""Logika sinyal & skor triangulasi (sengaja sederhana dan bisa dijelaskan).

Unit = sel (wilayah x minggu ISO). Tiga lapisan, masing-masing aktif/tidak:

MANUSIA  (per sumber & per indikator ILI / SARI)
  1. Baseline historis: nilai minggu yang sama +/-2 minggu pada tahun-tahun sebelumnya
     (maks. 5 tahun; butuh >= 2 tahun dan >= 5 titik). Ambang = rata-rata + 2 SD.
  2. Bila historis tidak cukup: ambang = 1,5 x rata-rata 4 minggu sebelumnya
     (butuh >= 3 dari 4 minggu terisi dan rata-rata > 0), yaitu "naik > 50%".
  Aktif bila kasus > ambang DAN kasus >= MIN_KASUS (mencegah sinyal dari angka sangat kecil).
  Pemicu tambahan dari pedoman resmi (settings.ATURAN_TAMBAHAN_SKDR, bawaan aktif; aturan M3 dan M4 di aturan.py):
  SARI naik >= 2x dari minggu sebelumnya; ILI/SARI naik 3 minggu berturut-turut. Tetap mensyaratkan kasus >= MIN_KASUS.
  Minggu tanpa laporan TIDAK dianggap nol.

HEWAN
  Aktif bila ada laporan mati mendadak (>= MIN_MATI_MENDADAK) atau lab zoonosis positif
  di wilayah itu ATAU wilayah tetangganya, dalam rentang +/-2 minggu.

LINGKUNGAN (curah hujan, suhu rata-rata; per sumber)
  z = (nilai - rata-rata) / SD riwayat wilayah itu sendiri pada minggu yang sama +/-2 minggu
  di tahun-tahun sebelumnya (>= 8 titik); bila kurang, seluruh riwayat 3 tahun terakhir wilayah itu.
  Aktif bila |z| > 1,5.

  Kejadian BULANAN (Sitrep PKH/iSIKHNAS): satu kejadian kab/kota pada bulan B dianggap 'jendela kejadian' yang
  mencakup SEMUA minggu ISO yang beririsan dengan bulan B (jumlah tidak dibagi ke minggu); jendela +/-2 minggu
  di atas tetap berlaku, sehingga efektifnya bulan B +/-2 minggu. Hanya penyakit di settings.PENYAKIT_HEWAN_RELEVAN
  (bawaan: HPAI) yang menyalakan lapisan; penyakit lain ditampilkan sebagai informasi.

KONTEKS NASIONAL (bukan lapisan): positivitas influenza nasional WHO FluNet minggu itu > rata-rata + 2 SD minggu
  yang sama +/-2 pada tahun-tahun sebelumnya (>= 2 tahun, >= 5 titik, >= 10 spesimen/minggu). Ditampilkan pada sel
  dan sinyal; TIDAK menambah skor kecuali settings.KONTEKS_MASUK_SKOR = True (maka +1, maksimum 3).
  Data nasional/provinsi tidak pernah dipecah ke sel kab/kota.

JENDELA LAG (settings; bawaan = perilaku di atas): LAG_LINGKUNGAN_MINGGU = N membuat lapisan lingkungan aktif bila anomali
  muncul pada minggu itu atau salah satu dari N minggu sebelumnya (pendorong mendahului kasus; alasan menyebut lag-nya);
  JENDELA_HEWAN_SEBELUM / JENDELA_HEWAN_SESUDAH membuat jendela kejadian hewan asimetris (N minggu sebelum s.d. M minggu
  sesudah). Nilainya tidak ditetapkan dari literatur: perkirakan dengan `manage.py perkiraan_lag`.

PRIOR MUSIMAN NASIONAL (opsional, settings.PRIOR_MUSIMAN_NASIONAL, MATI bawaan): bila baseline historis lokal belum cukup, ambang cadangan
  "1,5 x rata-rata 4 minggu" dikalikan rasio musiman R dari seri nasional WHO FluID (surveilans/prior.py). Alasan sel menyebut R dan
  jumlah tahun. Baseline historis lokal TIDAK berubah. Uji nyata menunjukkan prior ini belum terbukti membantu (README 6d).

SKOR = jumlah lapisan aktif (0-3). 2 = "perlu ditinjau", 3 = "prioritas".
Skor dihitung terpisah per MODE data: publik (data asli), sintetis (data contoh), gabungan.
Skor adalah alat bantu penapisan; keputusan tetap di tangan analis.
"""
from collections import defaultdict
from datetime import date
from statistics import mean, stdev

from django.conf import settings
from django.db import transaction

from .models import (DataHewan, DataLingkungan, DataManusia, KejadianHewanBulanan, PeriodeLaporan, SelSkor, SeriKonteks,
                     Sinyal, SumberData, Wilayah)

Z_MANUSIA = 2.0
JENDELA_MUSIM = 2           # +/- minggu di sekitar minggu yang sama
MAKS_TAHUN_HISTORIS = 5
MIN_TAHUN_HISTORIS = 2
MIN_TITIK_HISTORIS = 5
FAKTOR_TREN = 1.5           # > 50% di atas rata-rata 4 minggu
MIN_KASUS = 5
JENDELA_HEWAN_MINGGU = 2
MIN_MATI_MENDADAK = 1
Z_LINGKUNGAN = 1.5
MIN_TITIK_LINGKUNGAN = 8

MIN_SPESIMEN_KONTEKS = 10
SKOR_MULAI_PUBLIK = (2024, 1)   # minggu pertama yang diberi skor pada mode publik/gabungan (riwayat lebih tua = baseline)
MODE = ("publik", "sintetis", "gabungan")

LABEL_INDIKATOR = {"jumlah_ili": "ILI", "jumlah_sari": "SARI", "curah_hujan_mm": "curah hujan", "suhu_rata_c": "suhu"}


def parameter_lag():
    """(lag_lingkungan, hewan_sebelum, hewan_sesudah) dari settings, dibaca saat dihitung (mudah di-override pada uji)."""
    return (max(0, int(getattr(settings, "LAG_LINGKUNGAN_MINGGU", 0))),
            max(0, int(getattr(settings, "JENDELA_HEWAN_SEBELUM", JENDELA_HEWAN_MINGGU))),
            max(0, int(getattr(settings, "JENDELA_HEWAN_SESUDAH", JENDELA_HEWAN_MINGGU))))


def senin(tahun, minggu):
    return date.fromisocalendar(tahun, minggu, 1).toordinal()


def minggu_dari_ordinal(o):
    t, m, _ = date.fromordinal(o).isocalendar()
    return t, m


def _titik_musiman(seri, o, maks_tahun=MAKS_TAHUN_HISTORIS):
    """Nilai di minggu yang sama +/-JENDELA_MUSIM pada tahun-tahun sebelumnya."""
    t, m = minggu_dari_ordinal(o)
    nilai, tahun_ada = [], set()
    for y in range(t - maks_tahun, t):
        mm = m
        while mm > 0:
            try:
                pusat = senin(y, mm)
                break
            except ValueError:  # minggu 53 tidak ada di tahun y
                mm -= 1
        for off in range(-JENDELA_MUSIM, JENDELA_MUSIM + 1):
            v = seri.get(pusat + 7 * off)
            if v is not None:
                nilai.append(v)
                tahun_ada.add(y)
    return nilai, tahun_ada


def ambang_manusia(seri, o, prior=None):
    """Kembalikan (ambang, metode) atau (None, alasan). prior: fn(ordinal) -> (R, n_tahun) | None (opsional, aturan cadangan)."""
    hist, tahun_ada = _titik_musiman(seri, o)
    if len(tahun_ada) >= MIN_TAHUN_HISTORIS and len(hist) >= MIN_TITIK_HISTORIS:
        return mean(hist) + Z_MANUSIA * stdev(hist), "historis rata-rata+2SD"
    trailing = [seri.get(o - 7 * k) for k in range(1, 5)]
    trailing = [v for v in trailing if v is not None]
    if len(trailing) >= 3 and mean(trailing) > 0:
        if prior is not None:
            r, n = prior(o)
            if r is not None:
                return (mean(trailing) * r * FAKTOR_TREN,
                        f"tren 4 minggu x prior musiman nasional (R={r:.2f}, {n} tahun)")
        return mean(trailing) * FAKTOR_TREN, "tren 4 minggu +50%"
    return None, "baseline belum cukup"


def pemicu_skdr(seri, o, indikator=None):
    """Pemicu tambahan dari pedoman resmi, diterapkan pada data sentinel mingguan (status Adaptasi; lihat aturan.py).

    M3: naik >= 2x dari minggu sebelumnya (Pedoman SKDR Lampiran 3, kode D pneumonia) -> hanya SARI (indikator berat).
        Minggu sebelumnya harus terlapor dan > 0 (minggu tanpa laporan bukan nol).
    M4: naik terus-menerus 3 minggu berturut-turut (Permenkes 1501/2010, kriteria KLB huruf b); keempat minggu harus terlapor.
    Keduanya tetap mensyaratkan kasus >= MIN_KASUS.
    """
    v = seri.get(o)
    if v is None or v < MIN_KASUS or not getattr(settings, "ATURAN_TAMBAHAN_SKDR", True):
        return []
    hasil = []
    p1, p2, p3 = (seri.get(o - 7 * k) for k in (1, 2, 3))
    if indikator == "jumlah_sari" and p1 and v >= 2 * p1:
        hasil.append(("M3", f"naik {v / p1:.1f}x dari minggu sebelumnya ({p1} menjadi {v})"))
    if None not in (p1, p2, p3) and p3 < p2 < p1 < v:
        hasil.append(("M4", f"naik 3 minggu berturut-turut ({p3}, {p2}, {p1}, {v})"))
    return hasil


def sinyal_manusia(seri, o, prior=None, indikator=None):
    v = seri.get(o)
    if v is None:
        return None
    ambang, metode = ambang_manusia(seri, o, prior)
    pemicu = []
    if ambang is not None and v > ambang and v >= MIN_KASUS:
        pemicu.append(("M1" if "historis" in metode else "M2", f"{v} > ambang {round(ambang, 1)} ({metode})"))
    pemicu += pemicu_skdr(seri, o, indikator)
    return {"aktif": bool(pemicu), "nilai": v, "ambang": None if ambang is None else round(ambang, 1), "metode": metode,
            "pemicu": pemicu}


def sinyal_lingkungan(seri, o):
    v = seri.get(o)
    if v is None:
        return None
    hist, _ = _titik_musiman(seri, o, maks_tahun=MAKS_TAHUN_HISTORIS)
    metode = "riwayat musiman wilayah"
    if len(hist) < MIN_TITIK_LINGKUNGAN:
        hist = [x for k, x in seri.items() if o - 3 * 364 <= k < o]
        metode = "riwayat 3 tahun wilayah"
    if len(hist) < MIN_TITIK_LINGKUNGAN:
        return {"aktif": False, "nilai": v, "z": None, "metode": "riwayat belum cukup"}
    sd = stdev(hist)
    if sd == 0:
        return {"aktif": False, "nilai": v, "z": None, "metode": metode}
    z = (v - mean(hist)) / sd
    return {"aktif": abs(z) > Z_LINGKUNGAN, "nilai": v, "z": round(z, 2), "metode": metode}


def _filter_mode(qs, mode):
    if mode == "publik":
        return qs.filter(is_sintetis=False)
    if mode == "sintetis":
        return qs.filter(is_sintetis=True)
    return qs


def minggu_dalam_bulan(tahun, bulan, aturan=None):
    """Ordinal Senin minggu ISO yang dipetakan ke bulan itu.

    aturan "beririsan" (bawaan, settings.PKH_JENDELA): semua minggu yang beririsan dengan bulan.
    aturan "kamis": hanya minggu yang hari Kamisnya jatuh di bulan itu (setiap minggu tepat satu bulan).
    """
    from django.conf import settings
    aturan = aturan or getattr(settings, "PKH_JENDELA", "beririsan")
    d = date(tahun, bulan, 1)
    akhir = date(tahun + (bulan == 12), bulan % 12 + 1, 1).toordinal() - 1
    semua = list(range(d.toordinal() - d.weekday(), akhir + 1, 7))
    if aturan == "kamis":
        return [o for o in semua if date.fromordinal(o + 3).month == bulan]
    return semua


def konteks_nasional(mode="publik"):
    """{ordinal_senin: {'aktif': bool, 'teks': str}} dari positivitas influenza WHO FluNet nasional."""
    if mode == "sintetis":
        return {}
    qs = SeriKonteks.objects.filter(sumber_id="who_flunet", tingkat="nasional", indikator__in=["flu_positif", "flu_diperiksa"])
    qs = _filter_mode(qs, mode)
    d = defaultdict(dict)
    for r in qs.values("tahun", "minggu", "indikator", "nilai"):
        d[senin(r["tahun"], r["minggu"])][r["indikator"]] = r["nilai"]
    pct = {o: 100 * v["flu_positif"] / v["flu_diperiksa"] for o, v in d.items()
           if v.get("flu_diperiksa") and v["flu_diperiksa"] >= MIN_SPESIMEN_KONTEKS and v.get("flu_positif") is not None}
    out = {}
    for o, v in pct.items():
        hist, tahun_ada = _titik_musiman(pct, o)
        t, m = minggu_dari_ordinal(o)
        if len(tahun_ada) >= MIN_TAHUN_HISTORIS and len(hist) >= MIN_TITIK_HISTORIS:
            ambang = mean(hist) + Z_MANUSIA * stdev(hist)
            aktif = v > ambang
            teks = (f"Positivitas influenza nasional (WHO FluNet) {t}-W{m:02d}: {v:.0f}% "
                    f"({'di atas' if aktif else 'tidak di atas'} ambang {ambang:.0f}%, rata-rata+2SD musiman)")
        else:
            aktif, teks = False, f"Positivitas influenza nasional (WHO FluNet) {t}-W{m:02d}: {v:.0f}% (baseline belum cukup)"
        out[o] = {"aktif": aktif, "teks": teks}
    return out


def _muat(mode):
    nama = dict(SumberData.objects.values_list("kode", "nama"))
    relevan = set(getattr(settings, "PENYAKIT_HEWAN_RELEVAN", ["HPAI"]))
    tag = (lambda s: " [sintetis]" if s else "") if mode == "gabungan" else (lambda s: "")
    manusia = defaultdict(dict)    # wil -> {(sumber, indikator, sint): {ordinal: nilai}}
    for r in _filter_mode(DataManusia.objects, mode).values("wilayah_id", "sumber_id", "tahun", "minggu", "jumlah_ili",
                                                            "jumlah_sari", "is_sintetis"):
        o = senin(r["tahun"], r["minggu"])
        for ind in ("jumlah_ili", "jumlah_sari"):
            if r[ind] is not None:
                manusia[r["wilayah_id"]].setdefault((r["sumber_id"], ind, r["is_sintetis"]), {})[o] = r[ind]
    hewan_peristiwa = defaultdict(list)   # wil -> [(ordinal, teks)]
    hewan_lapor = set()                   # (wil, ordinal) ada laporan (termasuk nol)
    hewan_nasional = set()                # ordinal: sumber nasional (sitrep) sudah terbit untuk minggu itu
    for r in _filter_mode(DataHewan.objects, mode).values("wilayah_id", "sumber_id", "tahun", "minggu", "spesies",
                                                          "penyakit", "jumlah_mati_mendadak", "lab_positif", "is_sintetis"):
        if r["penyakit"] and r["penyakit"] not in relevan:
            continue
        o = senin(r["tahun"], r["minggu"])
        hewan_lapor.add((r["wilayah_id"], o))
        bagian = []
        if (r["jumlah_mati_mendadak"] or 0) >= MIN_MATI_MENDADAK:
            bagian.append(f"{r['jumlah_mati_mendadak']} mati mendadak")
        if (r["lab_positif"] or 0) > 0:
            bagian.append(f"{r['lab_positif']} lab positif")
        if bagian:
            hewan_peristiwa[r["wilayah_id"]].append(
                (o, f"{r['spesies'].replace('_', ' ')}: {', '.join(bagian)} ({nama.get(r['sumber_id'], r['sumber_id'])}"
                    f"{tag(r['is_sintetis'])}, {r['wilayah_id']}, {r['tahun']}-W{r['minggu']:02d}) [{'H3' if (r['lab_positif'] or 0) > 0 and r['penyakit'] in relevan else 'H1'}]"))
    if mode != "sintetis":
        for p in PeriodeLaporan.objects.filter(penyakit__in=relevan, bulan__isnull=False).values("tahun", "bulan"):
            hewan_nasional.update(minggu_dalam_bulan(p["tahun"], p["bulan"]))
        qs = _filter_mode(KejadianHewanBulanan.objects.filter(penyakit__in=relevan), mode)
        for k in qs.select_related("sumber"):
            jumlah = (f"kejadian {k.kejadian}, kasus {k.kasus}" if not k.bersama
                      else "baris gabungan beberapa kab/kota, jumlah tidak dapat dibagi")
            teks = (f"{k.penyakit} terkonfirmasi ({k.sumber.nama}{tag(k.is_sintetis)}), {k.wilayah_id}, "
                    f"bulan {k.tahun}-{k.bulan:02d}: {jumlah} [resolusi bulanan] [H2]")
            for o in minggu_dalam_bulan(k.tahun, k.bulan):
                hewan_peristiwa[k.wilayah_id].append((o, teks))
                hewan_lapor.add((k.wilayah_id, o))
    lingkungan = defaultdict(dict)
    tanpa_skor = tuple(getattr(settings, "SUMBER_TANPA_SKOR", ()))     # mis. open_meteo_era5: disimpan, dibandingkan, tidak dinilai
    for r in _filter_mode(DataLingkungan.objects, mode).exclude(sumber_id__in=tanpa_skor).values(
            "wilayah_id", "sumber_id", "tahun", "minggu", "curah_hujan_mm", "suhu_rata_c", "is_sintetis"):
        o = senin(r["tahun"], r["minggu"])
        for ind in ("curah_hujan_mm", "suhu_rata_c"):
            if r[ind] is not None:
                lingkungan[r["wilayah_id"]].setdefault((r["sumber_id"], ind, r["is_sintetis"]), {})[o] = r[ind]
    prior = {}
    if getattr(settings, "PRIOR_MUSIMAN_NASIONAL", False) and mode != "sintetis":
        from . import prior as _prior
        prior = _prior.bangun_prior(mode)
    return {"prior": prior, "nama": nama, "manusia": manusia, "hewan_peristiwa": hewan_peristiwa, "hewan_lapor": hewan_lapor,
            "hewan_nasional": hewan_nasional, "lingkungan": lingkungan, "tag": tag}


def hitung_sel(wil, o, tetangga, d, konteks=None):
    nama, tag = d["nama"], d["tag"]
    alasan = {"manusia": [], "hewan": [], "lingkungan": []}
    # Manusia
    m_aktif, m_ada = False, False
    for (s, ind, sint), seri in d["manusia"].get(wil, {}).items():
        hsl = sinyal_manusia(seri, o, (d.get("prior") or {}).get(ind), ind)
        if hsl is None:
            continue
        m_ada = True
        if hsl["aktif"]:
            m_aktif = True
            for kode_aturan, teks in hsl["pemicu"]:
                alasan["manusia"].append(
                    f"{nama.get(s, s)}{tag(sint)} {LABEL_INDIKATOR[ind]} {teks} [{kode_aturan}]")
    # Hewan
    lag_lingk, sebelum, sesudah = parameter_lag()
    jendela = range(-sebelum, sesudah + 1)
    h_ada = any((wil, o + 7 * k) in d["hewan_lapor"] or (o + 7 * k) in d["hewan_nasional"] for k in jendela)
    terlihat = set()
    for w in [wil] + tetangga:
        for po, teks in d["hewan_peristiwa"].get(w, []):
            if -7 * sebelum <= po - o <= 7 * sesudah:
                t = ("Wilayah sendiri: " if w == wil else "Wilayah tetangga: ") + teks
                if t not in terlihat:
                    terlihat.add(t)
                    alasan["hewan"].append(t)
    h_aktif = bool(alasan["hewan"])
    h_ada = h_ada or h_aktif
    # Lingkungan
    l_aktif, l_ada = False, False
    for (s, ind, sint), seri in d["lingkungan"].get(wil, {}).items():
        hsl, lag_pakai, ada_seri = None, 0, False
        for k in range(lag_lingk + 1):          # k = jumlah minggu pendorong mendahului minggu yang dinilai
            h = sinyal_lingkungan(seri, o - 7 * k)
            if h is None:
                continue
            ada_seri = True
            if h["aktif"] and (hsl is None or abs(h["z"]) > abs(hsl["z"])):
                hsl, lag_pakai = h, k
        if not ada_seri:
            continue
        l_ada = True
        if hsl is not None:
            l_aktif = True
            arah = "di atas" if hsl["z"] > 0 else "di bawah"
            lag_teks = f", {lag_pakai} minggu sebelumnya" if lag_pakai else ""
            alasan["lingkungan"].append(
                f"{nama.get(s, s)}{tag(sint)} {LABEL_INDIKATOR[ind]} {round(hsl['nilai'], 1)} (z={hsl['z']}, {arah} normal; "
                f"{hsl['metode']}{lag_teks}) [L1]")
    skor = int(m_aktif) + int(h_aktif) + int(l_aktif)
    k_aktif = False
    if konteks and o in konteks:
        k_aktif = konteks[o]["aktif"]
        alasan["konteks"] = [konteks[o]["teks"] + ("" if getattr(settings, "KONTEKS_MASUK_SKOR", False)
                                                    else " — konteks, tidak dihitung sebagai sektor bersinyal")]
        if k_aktif and getattr(settings, "KONTEKS_MASUK_SKOR", False):
            skor = min(3, skor + 1)
    return {
        "manusia_aktif": m_aktif, "hewan_aktif": h_aktif, "lingkungan_aktif": l_aktif,
        "ada_data_manusia": m_ada, "ada_data_hewan": h_ada, "ada_data_lingkungan": l_ada,
        "skor": skor, "alasan": alasan, "konteks_aktif": k_aktif,
    }


def _rentang(d, mode):
    semua_o = set()
    for per in list(d["manusia"].values()) + list(d["lingkungan"].values()):
        for seri in per.values():
            semua_o |= set(seri)
    semua_o |= {o for _, o in d["hewan_lapor"]}
    if not semua_o:
        return None
    o_awal, o_akhir = min(semua_o), max(semua_o)
    if mode != "sintetis":
        o_awal = max(o_awal, senin(*SKOR_MULAI_PUBLIK))
    return o_awal, o_akhir


def hitung_mode(mode):
    d = _muat(mode)
    SelSkor.objects.filter(mode=mode).delete()
    rentang = _rentang(d, mode)
    if rentang is None:
        return 0
    o_awal, o_akhir = rentang
    konteks = konteks_nasional(mode)
    wilayah = list(Wilayah.objects.prefetch_related("tetangga"))
    if mode == "sintetis":  # data contoh hanya mencakup sebagian kecil wilayah
        punya = set(d["manusia"]) | set(d["lingkungan"]) | {w for w, _ in d["hewan_lapor"]}
        wilayah = [w for w in wilayah if w.kode in punya]
    n = 0
    baru_sinyal = []
    ada = set(Sinyal.objects.filter(mode=mode).values_list("wilayah_id", "tahun", "minggu"))
    for w in wilayah:
        tetangga = [t.kode for t in w.tetangga.all()]
        sel = []
        for o in range(o_awal, o_akhir + 1, 7):
            t, m = minggu_dari_ordinal(o)
            h = hitung_sel(w.kode, o, tetangga, d, konteks)
            sel.append(SelSkor(mode=mode, wilayah=w, tahun=t, minggu=m, **h))
            if h["skor"] >= 2 and (w.kode, t, m) not in ada:
                baru_sinyal.append(Sinyal(mode=mode, wilayah_id=w.kode, tahun=t, minggu=m))
        SelSkor.objects.bulk_create(sel, batch_size=2000)
        n += len(sel)
    Sinyal.objects.bulk_create(baru_sinyal, batch_size=2000)
    return n


def mode_tersedia():
    """Mode yang punya data (urutan tampilan)."""
    out = []
    asli = any(m.objects.filter(is_sintetis=False).exists() for m in (DataManusia, DataHewan, DataLingkungan)) or \
        KejadianHewanBulanan.objects.filter(is_sintetis=False).exists() or \
        SeriKonteks.objects.filter(is_sintetis=False).exists()
    sint = any(m.objects.filter(is_sintetis=True).exists() for m in (DataManusia, DataHewan, DataLingkungan))
    if asli:
        out.append("publik")
    if sint:
        out.append("sintetis")
    if asli and sint:
        out.append("gabungan")
    return out


@transaction.atomic
def hitung_ulang_semua(mode=None):
    """Hitung ulang seluruh sel untuk semua mode (atau satu mode). Kembalikan jumlah sel."""
    if not mode:
        # hanya mode yang punya data (DB data nyata: publik saja; DB data contoh: sintetis saja)
        daftar = mode_tersedia()
        SelSkor.objects.exclude(mode__in=daftar).delete()
    else:
        daftar = [mode] if isinstance(mode, str) else list(mode)
    n = 0
    from . import koordinasi
    for md in daftar:
        n += hitung_mode(md)
        koordinasi.notifikasi_otomatis(md)
    return n
