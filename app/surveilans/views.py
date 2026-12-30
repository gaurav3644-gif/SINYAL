import csv
import io
import json
from collections import defaultdict
from datetime import date, timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Max, Min, Q
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from . import dukungan as D
from . import konteks as K
from . import koordinasi as KO_
from . import triangulasi
from .audit import catat
from .halaman import halamani
from .mode import LABEL_MODE, filter_mode, mode_aktif
from .models import (AuditLog, DataHewan, DataLingkungan, DataManusia, SelSkor, Sinyal, SumberData,
                     Unggahan, Wilayah)
from .peran import ADMIN_ANALIS, INPUT_DATA, bisa_analisis, punya_izin, wajib_izin, wajib_peran
from .sumber import SUMBER
from .validasi import KesalahanFile, buat_unggahan, impor_unggahan

TEMPLATE_DIR = settings.BASE_DIR / "templates_csv"


def _minggu_tersedia(mode):
    return list(SelSkor.objects.filter(mode=mode).values_list("tahun", "minggu").distinct().order_by("tahun", "minggu"))


def _minggu_terakhir(mode):
    m = _minggu_tersedia(mode)
    return m[-1] if m else (date.today().isocalendar()[0], date.today().isocalendar()[1])


def _parse_minggu(request, default=None):
    try:
        return int(request.GET["tahun"]), int(request.GET["minggu"])
    except (KeyError, ValueError):
        return default or _minggu_terakhir(mode_aktif(request))


# ---------------------------------------------------------------- Peta
def frontend_auth(request):
    """Lightweight session status for the public React homepage."""
    authenticated = request.user.is_authenticated
    response = JsonResponse({
        "authenticated": authenticated,
        "username": request.user.username if authenticated else None,
        "csrf_token": get_token(request) if authenticated else None,
    })
    response["Cache-Control"] = "private, no-store"
    return response


@login_required
def frontend_state(request):
    """Small, permission-checked bootstrap for the React frontend."""
    mode = mode_aktif(request)
    page = request.GET.get("page", "map")
    if page not in ("map", "forecast"):
        return JsonResponse({"error": "Unknown page"}, status=400)
    state = {
        "username": request.user.username,
        "is_staff": request.user.is_staff,
        "language": request.LANGUAGE_CODE,
        "csrf_token": get_token(request),
        "mode": mode,
    }
    if page == "map":
        state["weeks"] = [f"{year}-W{week:02d}" for year, week in _minggu_tersedia(mode)]
        state["national"] = K.panel_nasional(104) if mode != "sintetis" else None
    else:
        from .models import SeriKonteks
        available = {code[:2] for code in Wilayah.objects.values_list("kode", flat=True)}
        provinces = SeriKonteks.objects.filter(
            sumber_id="skdr_pdf", tingkat="provinsi", is_sintetis=False,
            indikator__in=("skdr_ili", "skdr_pneumonia"),
        ).values_list("kode", "nama").distinct()
        state["provinces"] = [{"code": code, "name": name} for code, name in sorted(provinces)
                              if code in available]
        state["national"] = K.panel_nasional(104) if mode != "sintetis" else None
    response = JsonResponse(state)
    response["Cache-Control"] = "private, no-store"
    return response


def peta(request):
    # Next.js owns the public homepage. Django's root is the legacy authenticated map.
    if not request.user.is_authenticated:
        return redirect("login")
    mode = mode_aktif(request)
    minggu = _minggu_tersedia(mode)
    t, m = _parse_minggu(request)
    idx = minggu.index((t, m)) if (t, m) in minggu else len(minggu) - 1
    panel = K.panel_nasional(104) if mode != "sintetis" else None
    return render(request, "surveilans/peta.html", {
        "strip": KO_.ringkasan_strip(request.user, mode),
        "minggu_json": [f"{a}-W{b:02d}" for a, b in minggu], "idx": max(idx, 0), "aktif": "peta",
        "panel": panel, "sumber_peta": _sumber_mode(mode),
    })


def _sumber_mode(mode):
    """Sumber kab/kota yang mengisi peta pada mode ini (untuk sitasi + tanggal data/lag)."""
    if mode == "sintetis":
        return []
    out = []
    for kode, model in (("chirps_v3", DataLingkungan), ("chirps", DataLingkungan), ("nasa_power", DataLingkungan)):
        r = model.objects.filter(sumber_id=kode, is_sintetis=False).order_by("-tahun", "-minggu").first()
        if r:
            out.append(K.info_sumber(kode, r.tahun, r.minggu))
    from .models import KejadianHewanBulanan
    r = KejadianHewanBulanan.objects.filter(is_sintetis=False).order_by("-tahun", "-bulan").first()
    if r:
        from .models import PeriodeLaporan
        p = PeriodeLaporan.objects.filter(sumber_id="pkh_sitrep").order_by("-tahun", "-bulan").first()
        out.append(K.info_sumber("pkh_sitrep", label=f"{p.tahun}-{p.bulan:02d} (bulanan)" if p else r.periode))
    return out


@login_required
def api_geo(request):
    """Geometri semua kab/kota (sekali muat, di-cache browser)."""
    fitur = [{"type": "Feature", "geometry": w.geojson,
              "properties": {"kode": w.kode, "nama": w.nama, "provinsi": w.provinsi}}
             for w in Wilayah.objects.all()]
    resp = JsonResponse({"type": "FeatureCollection", "features": fitur})
    resp["Cache-Control"] = "private, no-store"
    return resp


@login_required
def api_peta(request):
    mode = mode_aktif(request)
    t, m = _parse_minggu(request)
    sel = {s.wilayah_id: s for s in SelSkor.objects.filter(mode=mode, tahun=t, minggu=m).select_related("wilayah")}
    status = {s.wilayah_id: s.get_status_display() for s in Sinyal.objects.filter(mode=mode, tahun=t, minggu=m)}
    props = {}
    for kode, s in sel.items():
        props[kode] = {
            "nama": s.wilayah.nama, "provinsi": s.wilayah.provinsi,
            "skor": s.skor, "manusia": s.manusia_aktif, "hewan": s.hewan_aktif, "lingkungan": s.lingkungan_aktif,
            "ada": [s.ada_data_manusia, s.ada_data_hewan, s.ada_data_lingkungan],
            "alasan": s.alasan, "status": status.get(kode), "konteks": s.konteks_aktif,
            "saran": D.saran_sel(s),
        }
    ringkas = defaultdict(int)
    for s in sel.values():
        ringkas[s.skor] += 1
    konteks = next((s.alasan.get("konteks") for s in sel.values() if s.alasan.get("konteks")), None)
    return JsonResponse({"minggu": f"{t}-W{m:02d}", "mode": mode, "label_mode": LABEL_MODE[mode],
                         "tanggal": date.fromisocalendar(t, m, 1).strftime("%d %b %Y"),
                         "ringkas": ringkas, "props": props, "konteks": konteks,
                         "kualitas": D.kualitas_minggu(mode, t, m)})


# ---------------------------------------------------------------- Detail wilayah
@login_required
def wilayah_detail(request, kode):
    w = get_object_or_404(Wilayah, kode=kode)
    mode = mode_aktif(request)
    sumber = dict(SumberData.objects.values_list("kode", "nama"))
    seri = defaultdict(lambda: {"x": [], "y": []})
    terakhir = {}  # (sumber, sintetis) -> (tahun, minggu) data terbaru, untuk sitasi & lag

    def tambah(nama, tgl, v):
        seri[nama]["x"].append(tgl)
        seri[nama]["y"].append(v)

    def nm(r):
        terakhir[(r.sumber_id, r.is_sintetis)] = max(terakhir.get((r.sumber_id, r.is_sintetis), (0, 0)),
                                                      (r.tahun, r.minggu))
        tag = " [sintetis]" if r.is_sintetis else (" [publik]" if mode == "gabungan" else "")
        return sumber[r.sumber_id] + tag

    for r in filter_mode(DataManusia.objects.filter(wilayah=w), mode).order_by("tahun", "minggu"):
        tgl = r.tanggal_minggu.isoformat()
        if r.jumlah_ili is not None:
            tambah(f"ILI - {nm(r)}", tgl, r.jumlah_ili)
        if r.jumlah_sari is not None:
            tambah(f"SARI - {nm(r)}", tgl, r.jumlah_sari)
        if r.spesimen_diperiksa:
            tambah(f"% positif influenza - {nm(r)}", tgl,
                   round(100 * (r.influenza_positif or 0) / r.spesimen_diperiksa, 1))
    hewan = defaultdict(lambda: defaultdict(int))
    lab = defaultdict(int)
    for r in filter_mode(DataHewan.objects.filter(wilayah=w), mode):
        nm(r)
        tgl = r.tanggal_minggu.isoformat()
        hewan[r.get_spesies_display() + (" [sintetis]" if r.is_sintetis and mode == "gabungan" else "")][tgl] += \
            r.jumlah_mati_mendadak
        lab[tgl] += r.lab_positif or 0
    for r in filter_mode(DataLingkungan.objects.filter(wilayah=w), mode).order_by("tahun", "minggu"):
        tgl = r.tanggal_minggu.isoformat()
        if r.curah_hujan_mm is not None:
            tambah(f"Curah hujan (mm) - {nm(r)}", tgl, r.curah_hujan_mm)
        if r.suhu_rata_c is not None:
            tambah(f"Suhu (°C) - {nm(r)}", tgl, r.suhu_rata_c)
    # Kejadian hewan BULANAN (Sitrep PKH): ditampilkan sebagai pita jendela bulan, bukan angka mingguan
    relevan = set(settings.PENYAKIT_HEWAN_RELEVAN)
    tetangga = list(w.tetangga.all())
    kejadian = K.kejadian_hewan(w, [t.kode for t in tetangga]) if mode != "sintetis" else []
    jendela = []
    for k in kejadian:
        if k.wilayah_id == w.kode:
            mulai = date(k.tahun, k.bulan, 1)
            akhir = date(k.tahun + (k.bulan == 12), k.bulan % 12 + 1, 1)
            jendela.append({"x0": mulai.isoformat(), "x1": akhir.isoformat(), "penyakit": k.penyakit,
                            "relevan": k.penyakit in relevan,
                            "teks": f"{k.penyakit} {k.periode}: " + (f"{k.kejadian} kejadian, {k.kasus} kasus"
                                                                     if not k.bersama else "baris gabungan")})
    sel = list(SelSkor.objects.filter(mode=mode, wilayah=w).order_by("tahun", "minggu"))
    data = {
        "seri": seri,
        "hewan": {sp: {"x": sorted(v), "y": [v[k] for k in sorted(v)]} for sp, v in hewan.items()},
        "lab": {"x": [k for k in sorted(lab) if lab[k] > 0], "y": [lab[k] for k in sorted(lab) if lab[k] > 0]},
        "skor": {"x": [s.tanggal_minggu.isoformat() for s in sel], "y": [s.skor for s in sel]},
        "jendela": jendela,
        "fokus": None,
    }
    try:   # ?tahun=&minggu= -> grafik dipusatkan ke minggu itu (±26 minggu)
        f = date.fromisocalendar(int(request.GET["tahun"]), int(request.GET["minggu"]), 1)
        data["fokus"] = [(f - timedelta(weeks=26)).isoformat(), (f + timedelta(weeks=26)).isoformat(), f.isoformat()]
    except (KeyError, ValueError):
        pass
    sinyal = {(s.tahun, s.minggu): s for s in Sinyal.objects.filter(mode=mode, wilayah=w)}
    terbaru = [s for s in reversed(sel) if s.skor >= 1][:15]
    for s in terbaru:
        s.sinyal = sinyal.get((s.tahun, s.minggu))
    sitasi = []
    for (kode_s, sint), (t, m) in sorted(terakhir.items()):
        if sint:
            sitasi.append({"sitasi": f"{sumber.get(kode_s, kode_s)} — data contoh sintetis (bukan data nyata)",
                           "data_terakhir": f"{t}-W{m:02d}", "lisensi": ""})
        else:
            sitasi.append(K.info_sumber(kode_s, t, m))
    if kejadian:
        sitasi.append(K.info_sumber("pkh_sitrep", label=f"{kejadian[0].periode} (bulanan)"))
    panel = K.panel_nasional(104) if mode != "sintetis" else None
    tren = K.tren_provinsi(w.kode[:2]) if mode != "sintetis" else None
    pm25 = _pm25_wilayah(w) if mode != "sintetis" else None
    daftar_pd = list(w.penduduk.order_by("-tahun"))
    penduduk = next((p for p in daftar_pd if p.sumber_id == "bps_penduduk"), None) or (daftar_pd[0] if daftar_pd else None)
    penduduk_bps = bool(penduduk and penduduk.sumber_id == "bps_penduduk")    # angka resmi BPS diutamakan; WorldPop hanya cadangan
    if penduduk_bps:
        sitasi.append({"sitasi": f"Penduduk: Badan Pusat Statistik (BPS) {penduduk.tahun}, tabel unduhan dari bps.go.id; "
                                 "konteks, tidak memengaruhi sektor bersinyal", "data_terakhir": "", "lisensi": ""})
    elif penduduk:
        sitasi.append({"sitasi": f"Penduduk: WorldPop {penduduk.tahun} (CC BY 4.0), perkiraan grid 1 km yang dijumlahkan per kab/kota; "
                                 "bukan angka resmi BPS dan tidak memengaruhi sektor bersinyal", "data_terakhir": "", "lisensi": ""})
    titik_panas = _titik_panas_wilayah(w)
    ada_ili = any(k.startswith(("ILI", "SARI")) for k in seri)
    # Bukan lokasi sentinel: tunjukkan lokasi sentinel di provinsi yang sama (tetangga lebih dulu) dan pakai SKDR provinsi sebagai konteks
    sentinel_dekat = [] if ada_ili else _sentinel_provinsi(w, mode, {t.kode for t in tetangga})
    pakai_prov = bool(not ada_ili and tren and any(v is not None for v in tren["seri"].get("skdr_ili", [])))
    if titik_panas:
        sitasi.append({"sitasi": "Titik panas: NASA FIRMS (VIIRS NOAA-21 NRT), data terbuka; konteks, tidak memengaruhi sektor bersinyal. We acknowledge the use of "
                                 "data and/or imagery from NASA's Fire Information for Resource Management System (FIRMS) "
                                 "(https://earthdata.nasa.gov/firms), part of NASA's Earth Science Data and Information System (ESDIS).",
                       "data_terakhir": titik_panas["akhir"], "lisensi": ""})
    return render(request, "surveilans/wilayah.html", {
        "titik_panas": titik_panas,
        "penduduk": penduduk, "penduduk_bps": penduduk_bps,
        "penduduk_teks": f"{penduduk.jumlah:,}".replace(",", ".") if penduduk else "",
        "ada_ili": ada_ili, "sentinel_dekat": sentinel_dekat, "pakai_prov": pakai_prov,
        "w": w, "data": data, "ada_grafik": bool(seri) or bool(hewan) or any(lab.values()) or bool(titik_panas) or bool(pm25 and pm25.get("ada")) or pakai_prov,
        "tinggi_grafik": (900 if ada_ili else 520 + 140 * pakai_prov) + 150 * bool(titik_panas) + 150 * bool(pm25 and pm25.get("ada")), "terbaru": terbaru, "tetangga": tetangga, "aktif": "peta", "sitasi": sitasi, "pm25": pm25,
        "kejadian": kejadian, "relevan": sorted(relevan),
        "ada_relevan": any(k.penyakit in relevan for k in kejadian),
        "n_lain": sum(1 for k in kejadian if k.penyakit not in relevan), "panel": panel, "tren": tren,
    })


def _sentinel_provinsi(w, mode, kode_tetangga, batas=6):
    """Kab/kota lain di provinsi yang sama yang punya data ILI/SARI sentinel (tetangga lebih dulu)."""
    ada = (DataManusia.objects.filter(wilayah__kode__startswith=w.kode[:2]).exclude(wilayah=w)
           .filter(Q(jumlah_ili__isnull=False) | Q(jumlah_sari__isnull=False)))
    kode = set(filter_mode(ada, mode).values_list("wilayah_id", flat=True))
    daftar = list(Wilayah.objects.filter(kode__in=kode).order_by("nama"))
    daftar.sort(key=lambda x: x.kode not in kode_tetangga)
    return daftar[:batas]


def _titik_panas_wilayah(w):
    """Jumlah titik panas (NASA FIRMS) di kab/kota ini pada 4 minggu terakhir yang sudah ditarik; None bila belum pernah ditarik."""
    from .models import PeriodeLaporan, TitikPanasMingguan
    akhir = PeriodeLaporan.objects.filter(sumber_id="firms_viirs").order_by("-tahun", "-minggu").first()
    if not akhir:
        return None
    o = triangulasi.senin(akhir.tahun, akhir.minggu)
    empat = {triangulasi.minggu_dari_ordinal(o - 7 * k) for k in range(4)}
    baris = {(r.tahun, r.minggu): r for r in TitikPanasMingguan.objects.filter(wilayah=w)}
    jumlah = sum(r.jumlah for k, r in baris.items() if k in empat)
    # deret mingguan untuk grafik: semua minggu yang sudah ditarik (minggu tanpa baris = nol titik)
    minggu = list(PeriodeLaporan.objects.filter(sumber_id="firms_viirs").order_by("tahun", "minggu").values_list("tahun", "minggu"))
    seri = {"x": [date.fromisocalendar(t, m, 1).isoformat() for t, m in minggu],
            "y": [baris[(t, m)].jumlah if (t, m) in baris else 0 for t, m in minggu],
            "frp": [round(baris[(t, m)].frp_total) if (t, m) in baris else 0 for t, m in minggu]}
    return {"jumlah": jumlah, "akhir": f"{akhir.tahun}-W{akhir.minggu:02d}", "seri": seri, "n_minggu": len(minggu)}


def _pm25_wilayah(w):
    """PM2.5 mingguan di wilayah ini (model CAMS dan/atau stasiun OpenAQ). PEMBANDING VALIDASI: tidak ikut skor."""
    from .konektor import catatan_lisensi
    from .models import UdaraMingguan
    seri = {}
    qs = UdaraMingguan.objects.filter(stasiun__wilayah=w, parameter="pm25").select_related("stasiun").order_by("tahun", "minggu")
    for r in qs:
        s = seri.setdefault(r.stasiun_id, {
            "nama": "Model CAMS (Open-Meteo)" if r.stasiun.sumber_id == "open_meteo_cams" else f"Stasiun {r.stasiun.nama}",
            "sumber": r.stasiun.sumber_id, "x": [], "y": [], "maks": [], "terakhir": None})
        s["x"].append(date.fromisocalendar(r.tahun, r.minggu, 1).isoformat())
        s["y"].append(round(r.rerata, 1))
        s["maks"].append(round(r.maks, 1))
        s["terakhir"] = f"{r.tahun}-W{r.minggu:02d}"
    if not seri:
        return {"seri": [], "lisensi": [], "ada": False}
    return {"seri": list(seri.values()), "ada": True,
            "lisensi": sorted({catatan_lisensi(s["sumber"]) for s in seri.values() if catatan_lisensi(s["sumber"])})}


# ---------------------------------------------------------------- Daftar sinyal
def _sinyal_qs(request):
    mode = mode_aktif(request)
    qs = Sinyal.objects.filter(mode=mode).select_related("wilayah", "diperbarui_oleh")
    from .views_tinjauan import _lingkup
    kode_l = _lingkup(request)[0]   # hierarki daerah: pengguna bertugas wilayah otomatis dibatasi ke cakupannya
    if kode_l is not None:
        qs = qs.filter(wilayah_id__in=kode_l)
    sel = {(s.wilayah_id, s.tahun, s.minggu): s for s in SelSkor.objects.filter(mode=mode, skor__gte=2)}
    st = request.GET.get("status") or ""
    skor = request.GET.get("skor") or ""
    tahun = request.GET.get("tahun") or ""
    wil = request.GET.get("wilayah") or ""
    cari = (request.GET.get("q") or "").strip()[:60]
    if st:
        qs = qs.filter(status=st)
    if tahun.isdigit():
        qs = qs.filter(tahun=int(tahun))
    if wil:
        qs = qs.filter(wilayah_id=wil)
    if cari:   # cari kota/kabupaten: nama, provinsi, atau awalan kode
        qs = qs.filter(Q(wilayah__nama__icontains=cari) | Q(wilayah__provinsi__icontains=cari) | Q(wilayah__kode__startswith=cari))
    baris = []
    sementara = D.minggu_sementara(mode)
    for s in qs.order_by("-tahun", "-minggu", "wilayah_id"):
        c = sel.get((s.wilayah_id, s.tahun, s.minggu))
        if c is None:  # skor sudah turun < 2 setelah hitung ulang
            continue
        if skor.isdigit() and c.skor != int(skor):
            continue
        s.sel = c
        s.sementara = (s.tahun, s.minggu) in sementara
        s.saran = D.saran_sel(c)
        baris.append(s)
    return baris


@login_required
def sinyal_list(request):
    baris = _sinyal_qs(request)
    ringkas = {"prioritas": sum(1 for s in baris if s.sel.skor == 3), "ditinjau": sum(1 for s in baris if s.sel.skor == 2),
               "baru": sum(1 for s in baris if s.status == "baru"),
               "diteruskan": sum(1 for s in baris if s.status == "diteruskan")}
    potongan, hal = halamani(request, baris, 50)
    ctx = {"baris": potongan, "hal": hal, "total": len(baris), "ringkas": ringkas, "status_pilihan": Sinyal.STATUS, "verifikasi_pilihan": Sinyal.VERIFIKASI,
           "wilayah": Wilayah.objects.filter(kode__in=Sinyal.objects.filter(mode=mode_aktif(request)).values("wilayah_id")),
           "tahun_pilihan": sorted({t for t, _ in _minggu_tersedia(mode_aktif(request))}, reverse=True),
           "f": request.GET, "aktif": "sinyal"}
    from .views_tinjauan import _lingkup
    _, ctx["lingkup"], _, ctx["lingkup_pilihan"] = _lingkup(request)
    if request.headers.get("HX-Request"):
        return render(request, "surveilans/_sinyal_tabel.html", ctx)
    return render(request, "surveilans/sinyal.html", ctx)


@login_required
@require_POST
@wajib_izin("ubah_status_sinyal")
def sinyal_status(request, pk):
    s = get_object_or_404(Sinyal.objects.select_related("wilayah"), pk=pk)
    status = request.POST.get("status")
    if status not in dict(Sinyal.STATUS):
        return HttpResponse("Status tidak valid", status=400)
    hasil = request.POST.get("hasil_verifikasi", s.hasil_verifikasi)
    if hasil not in dict(Sinyal.VERIFIKASI):
        return HttpResponse("Hasil verifikasi tidak valid", status=400)
    lama = {"status": s.status, "catatan": s.catatan, "hasil_verifikasi": s.hasil_verifikasi}
    s.status = status
    s.catatan = (request.POST.get("catatan") or "")[:2000]
    if "upaya" in request.POST:
        s.upaya = request.POST["upaya"][:2000]
    if "rencana_tindak_lanjut" in request.POST:
        s.rencana_tindak_lanjut = request.POST["rencana_tindak_lanjut"][:2000]
    if hasil != s.hasil_verifikasi:       # waktu verifikasi dicatat saat hasilnya berubah dari 'belum'
        from django.utils import timezone
        s.waktu_verifikasi = timezone.now() if hasil != "belum" else None
    s.hasil_verifikasi = hasil
    s.diperbarui_oleh = request.user
    s.save()
    catat(request, "ubah_status_sinyal", f"{s.wilayah_id} {s.tahun}-W{s.minggu:02d} ({s.mode})",
          {"lama": lama, "baru": {"status": s.status, "catatan": s.catatan, "hasil_verifikasi": s.hasil_verifikasi}})
    kembali = request.POST.get("kembali") or ""
    if kembali.startswith("/tinjauan/") and not kembali.startswith("//"):   # dikirim dari baris Tinjauan temuan: kembali ke baris itu
        messages.success(request, f"Tindak lanjut {s.wilayah.nama} {s.tahun}-W{s.minggu:02d} disimpan.")
        return redirect(f"{kembali}#t-{s.wilayah_id}")
    s.sel = SelSkor.objects.filter(mode=s.mode, wilayah_id=s.wilayah_id, tahun=s.tahun, minggu=s.minggu).first()
    s.sementara = (s.tahun, s.minggu) in D.minggu_sementara(s.mode)
    s.saran = D.saran_sel(s.sel) if s.sel else None
    return render(request, "surveilans/_sinyal_baris.html", {"s": s, "status_pilihan": Sinyal.STATUS, "verifikasi_pilihan": Sinyal.VERIFIKASI,
                                                            "bisa_analisis": True, "bisa_ubah_status": True, "disimpan": True})


# ---------------------------------------------------------------- Unggah
@login_required
@wajib_izin("unggah")
def unggah(request):
    if request.method == "POST":
        kode = request.POST.get("sumber")
        f = request.FILES.get("file")
        if kode not in SUMBER or not f:
            messages.error(request, "Pilih sumber data dan file CSV.")
        elif not f.name.lower().endswith(".csv"):
            messages.error(request, "Hanya file .csv yang diterima.")
        elif f.size > settings.MAX_UPLOAD_BYTES:
            messages.error(request, "File terlalu besar (maks. 5 MB).")
        else:
            try:
                u = buat_unggahan(kode, f.name, f.read(), pengguna=request.user)
            except KesalahanFile as e:
                messages.error(request, f"File tidak dapat diproses: {e}")
                catat(request, "unggah_gagal", f.name, {"sumber": kode, "error": str(e)})
            else:
                catat(request, "unggah_validasi", f"Unggahan #{u.pk} {u.nama_file}",
                      {"sumber": kode, "sha256": u.sha256, "lolos": u.jumlah_lolos,
                       "peringatan": u.jumlah_peringatan, "ditolak": u.jumlah_ditolak})
                return redirect("unggahan_detail", pk=u.pk)
    sumber = [{"kode": k, **v, "header": ",".join(_header(k))} for k, v in SUMBER.items()]
    return render(request, "surveilans/unggah.html", {
        "sumber": sumber, "riwayat": Unggahan.objects.select_related("sumber", "pengunggah")[:20], "aktif": "unggah"})


def _header(k):
    from .sumber import header_template
    return header_template(k)


@login_required
@wajib_izin("unggah")
def unggahan_detail(request, pk):
    u = get_object_or_404(Unggahan.objects.select_related("sumber", "pengunggah"), pk=pk)
    filt = request.GET.get("status") or ""
    baris = [b for b in u.laporan if not filt or b["status"] == filt]
    if not filt:  # tampilkan masalah lebih dulu
        urut = {"ditolak": 0, "peringatan": 1, "lolos": 2}
        baris = sorted(baris, key=lambda b: (urut[b["status"]], b["baris"]))
    tarik = None
    if u.status == "diimpor" and punya_izin(request.user, "tarik_kembali_unggahan"):
        from .validasi import ringkasan_tarik
        tarik = ringkasan_tarik(u)
    return render(request, "surveilans/unggahan.html", {
        "tarik": tarik, "u": u, "baris": baris[:500], "total_tampil": len(baris), "filt": filt, "aktif": "unggah"})


@login_required
@require_POST
@wajib_izin("impor")
def unggahan_impor(request, pk):
    u = get_object_or_404(Unggahan, pk=pk)
    if u.status != "divalidasi":
        messages.warning(request, "Unggahan ini sudah diproses.")
        return redirect("unggahan_detail", pk=pk)
    if request.POST.get("aksi") == "batal":
        u.status = "dibatalkan"
        u.save(update_fields=["status"])
        catat(request, "unggah_batal", f"Unggahan #{u.pk}")
        messages.info(request, "Unggahan dibatalkan; tidak ada data yang diimpor.")
        return redirect("unggah")
    hasil = impor_unggahan(u)
    n = triangulasi.hitung_ulang_semua(mode=["sintetis", "gabungan"] if u.is_sintetis else ["publik", "gabungan"])
    catat(request, "unggah_impor", f"Unggahan #{u.pk} {u.nama_file}", {**hasil, "sel_dihitung": n})
    messages.success(request, f"Impor selesai: {hasil['baru']} baris baru, {hasil['diperbarui']} diperbarui. "
                              f"Sinyal dihitung ulang ({n} sel).")
    return redirect("unggahan_detail", pk=pk)


@login_required
@require_POST
@wajib_izin("tarik_kembali_unggahan")
def unggahan_tarik(request, pk):
    """Tarik kembali unggahan yang sudah diimpor: hapus barisnya, pulihkan nilai yang ditimpa, hitung ulang skor."""
    from .models import Notifikasi
    from .validasi import tarik_kembali
    u = get_object_or_404(Unggahan, pk=pk)
    if u.status != "diimpor":
        messages.warning(request, "Hanya unggahan berstatus Diimpor yang dapat ditarik kembali.")
        return redirect("unggahan_detail", pk=pk)
    hasil = tarik_kembali(u)
    modes = ["sintetis", "gabungan"] if u.is_sintetis else ["publik", "gabungan"]
    n = triangulasi.hitung_ulang_semua(mode=modes)
    # notifikasi otomatis yang belum dibaca untuk sel yang skornya kini di bawah 2: tidak relevan lagi
    from .models import SelSkor
    ditarik = 0
    for nt in Notifikasi.objects.filter(otomatis=True, status="baru", sinyal__mode__in=modes).select_related("sinyal"):
        s = nt.sinyal
        if not SelSkor.objects.filter(mode=s.mode, wilayah_id=s.wilayah_id, tahun=s.tahun, minggu=s.minggu, skor__gte=2).exists():
            nt.delete()
            ditarik += 1
    catat(request, "unggah_tarik", f"Unggahan #{u.pk} {u.nama_file}", {**hasil, "sel_dihitung": n, "notifikasi_dihapus": ditarik})
    messages.success(request, f"Unggahan ditarik kembali: {hasil['dihapus']} baris dihapus, {hasil['dipulihkan']} baris dikembalikan "
                              f"ke nilai sebelumnya. Skor dihitung ulang ({n} sel)"
                              + (f"; {ditarik} notifikasi otomatis yang belum dibaca dihapus." if ditarik else "."))
    return redirect("unggahan_detail", pk=pk)


@login_required
def template_csv(request, kode):
    if kode not in SUMBER:
        raise Http404
    p = TEMPLATE_DIR / f"template_{kode}.csv"
    if not p.exists():
        raise Http404
    return FileResponse(open(p, "rb"), as_attachment=True, filename=p.name, content_type="text/csv")


# ---------------------------------------------------------------- Kelengkapan
@login_required
def kelengkapan(request):
    mode = mode_aktif(request)
    t_akhir, m_akhir = _minggu_terakhir(mode)
    try:
        n = max(4, min(52, int(request.GET.get("n", 12))))
    except ValueError:
        n = 12
    o_akhir = triangulasi.senin(t_akhir, m_akhir)
    ordinals = [o_akhir - 7 * k for k in range(n - 1, -1, -1)]
    minggu = [triangulasi.minggu_dari_ordinal(o) for o in ordinals]
    pilih = request.GET.get("sumber") or "skdr"
    sumber = list(SumberData.objects.all())
    lapor = defaultdict(set)  # (sumber, wilayah) -> {(t,m)}
    tahun_set = {t for t, _ in minggu}
    for model in (DataManusia, DataHewan, DataLingkungan):
        for r in filter_mode(model.objects.filter(tahun__in=tahun_set), mode).values_list(
                "sumber_id", "wilayah_id", "tahun", "minggu").distinct():
            if (r[2], r[3]) in minggu:
                lapor[(r[0], r[1])].add((r[2], r[3]))
    ada_sumber = {k[0] for k in lapor}
    sumber = [s for s in sumber if s.kode in ada_sumber] or sumber[:1]
    if pilih not in ada_sumber and sumber:
        pilih = sumber[0].kode
    punya = {k[1] for k in lapor}
    wilayah = [w for w in Wilayah.objects.all() if w.kode in punya]
    matriks = []
    for w in wilayah:
        sel = []
        for s in sumber:
            k = len(lapor[(s.kode, w.kode)])
            sel.append({"pct": round(100 * k / n), "k": k})
        grid = [((t, m) in lapor[(pilih, w.kode)]) for t, m in minggu]
        matriks.append({"w": w, "sel": sel, "grid": grid})
    prov = request.GET.get("prov") or ""
    cari = (request.GET.get("q") or "").strip()[:60].lower()
    provinsi_pilihan = sorted({r["w"].provinsi for r in matriks})
    if prov:
        matriks = [r for r in matriks if r["w"].provinsi == prov]
    if cari:
        matriks = [r for r in matriks if cari in r["w"].nama.lower()]
    matriks, hal = halamani(request, matriks, 40)
    return render(request, "surveilans/kelengkapan.html", {
        "hal": hal, "prov": prov, "q": cari, "provinsi_pilihan": provinsi_pilihan,
        "sumber": sumber, "matriks": matriks, "n": n, "minggu": [f"W{m:02d}" for _, m in minggu],
        "periode": f"{minggu[0][0]}-W{minggu[0][1]:02d} s.d. {t_akhir}-W{m_akhir:02d}", "pilih": pilih,
        "nama_pilih": dict((s.kode, s.nama) for s in sumber).get(pilih, pilih), "aktif": "kelengkapan"})


# ---------------------------------------------------------------- Ekspor
def _aman(v):
    """Cegah CSV/Excel formula injection."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + v
    return v


LISENSI_SINTETIS = "DATA CONTOH SINTETIS buatan komputer — bukan data nyata; jangan dipublikasikan sebagai data surveilans."


def _sumber_lisensi(mode):
    """Daftar (sumber, sitasi, lisensi) untuk lembar 'Sumber dan lisensi' ekspor."""
    from .models import KejadianHewanBulanan, SeriKonteks
    baris = []
    if mode != "sintetis":
        kode = set()
        for model in (DataManusia, DataHewan, DataLingkungan, KejadianHewanBulanan, SeriKonteks):
            kode |= set(model.objects.filter(is_sintetis=False).values_list("sumber_id", flat=True).distinct())
        for k in sorted(kode):
            baris.append([k, K.SITASI.get(k, k), K.LISENSI.get(k, "lihat README")])
    if mode != "publik":
        for model in (DataManusia, DataHewan, DataLingkungan):
            for k in sorted(set(model.objects.filter(is_sintetis=True).values_list("sumber_id", flat=True).distinct())):
                baris.append([k + " (sintetis)", "Data contoh buatan surveilans/sintetis.py", LISENSI_SINTETIS])
    return baris


def _tulis(fmt, nama, header, rows, judul, lisensi):
    if fmt == "csv":
        buf = io.StringIO()
        wr = csv.writer(buf)
        wr.writerow(header)
        for r in rows:
            wr.writerow([_aman(v) for v in r])
        resp = HttpResponse(buf.getvalue().encode("utf-8-sig"), content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="{nama}.csv"'
        return resp
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append([judul])
    ws["A1"].font = Font(bold=True)
    ws.append(header)
    for c in ws[2]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E79")
    for r in rows:
        ws.append([_aman(v) for v in r])
    ws.freeze_panes = "A3"
    ws2 = wb.create_sheet("Sumber dan lisensi")
    ws2.append(["sumber", "sitasi", "lisensi / syarat penggunaan"])
    for c in ws2[1]:
        c.font = Font(bold=True)
    for r in lisensi:
        ws2.append(r)
    ws2.append([])
    ws2.append(["Catatan", "Data nasional/provinsi (WHO, SKDR PDF) tidak dipecah ke kab/kota. Sitrep PKH berresolusi "
                "bulanan (jendela minggu ISO bulan tsb). Skor adalah alat bantu penapisan, bukan konfirmasi KLB.", ""])
    out = io.BytesIO()
    wb.save(out)
    resp = HttpResponse(out.getvalue(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{nama}.xlsx"'
    return resp


@login_required
def ekspor(request):
    mode = mode_aktif(request)
    rentang = SelSkor.objects.filter(mode=mode).aggregate(a=Min("tahun"), b=Max("tahun"))
    if request.GET.get("format") not in ("csv", "xlsx"):
        return render(request, "surveilans/ekspor.html", {
            "rentang": rentang, "aktif": "ekspor", "lisensi": _sumber_lisensi(mode),
            "tahun_pilihan": sorted({t for t, _ in _minggu_tersedia(mode)}, reverse=True)})
    fmt = request.GET["format"]
    jenis = request.GET.get("jenis", "sinyal")
    lisensi = _sumber_lisensi(mode)
    teks_lisensi = " | ".join(f"{a}: {c}" for a, _, c in lisensi)
    sintetis = {"publik": "tidak", "sintetis": "ya", "gabungan": "campuran"}[mode]
    tahun = request.GET.get("tahun") or ""
    if jenis == "konteks":
        from .models import SeriKonteks
        qs = SeriKonteks.objects.select_related("sumber").order_by("sumber_id", "tingkat", "kode", "indikator", "tahun", "minggu")
        qs = filter_mode(qs, mode)
        if tahun.isdigit():
            qs = qs.filter(tahun=int(tahun))
        header = ["data_sintetis", "sumber", "tingkat", "kode_wilayah", "nama_wilayah", "indikator", "tahun", "minggu",
                  "nilai", "catatan", "lisensi"]
        rows = [["ya" if r.is_sintetis else "tidak", r.sumber_id, r.tingkat, r.kode, r.nama, r.indikator, r.tahun,
                 r.minggu, r.nilai, r.catatan, K.LISENSI.get(r.sumber_id, "")] for r in qs]
    elif jenis == "kejadian_hewan":
        from .models import KejadianHewanBulanan
        qs = filter_mode(KejadianHewanBulanan.objects.select_related("wilayah"), mode).order_by("tahun", "bulan", "penyakit")
        if tahun.isdigit():
            qs = qs.filter(tahun=int(tahun))
        header = ["data_sintetis", "sumber", "penyakit", "tahun", "bulan", "kode_wilayah", "nama_wilayah", "kejadian",
                  "kasus", "desa", "baris_gabungan", "teks_asli", "catatan", "lisensi"]
        rows = [["ya" if r.is_sintetis else "tidak", r.sumber_id, r.penyakit, r.tahun, r.bulan, r.wilayah_id,
                 r.wilayah.nama, r.kejadian, r.kasus, r.desa, r.bersama, r.teks_asli, r.catatan,
                 K.LISENSI.get(r.sumber_id, "")] for r in qs]
    else:
        qs = SelSkor.objects.filter(mode=mode).select_related("wilayah").order_by("tahun", "minggu", "wilayah_id")
        if tahun.isdigit():
            qs = qs.filter(tahun=int(tahun))
        if jenis == "sinyal":
            qs = qs.filter(skor__gte=2)
        status = {(s.wilayah_id, s.tahun, s.minggu): s for s in Sinyal.objects.filter(mode=mode)}
        header = ["data_sintetis", "mode_data", "kode_wilayah", "nama_wilayah", "provinsi", "tahun", "minggu",
                  "tanggal_senin", "skor", "kategori", "manusia_aktif", "hewan_aktif", "lingkungan_aktif",
                  "ada_data_manusia", "ada_data_hewan", "ada_data_lingkungan", "status_sinyal", "catatan_analis",
                  "alasan_manusia", "alasan_hewan", "alasan_lingkungan", "konteks_nasional_aktif", "alasan_konteks",
                  "sumber_dan_lisensi"]
        rows = []
        for c in qs:
            s = status.get((c.wilayah_id, c.tahun, c.minggu))
            rows.append([sintetis, mode, c.wilayah_id, c.wilayah.nama, c.wilayah.provinsi, c.tahun, c.minggu,
                         c.tanggal_minggu.isoformat(), c.skor, c.kategori, c.manusia_aktif, c.hewan_aktif,
                         c.lingkungan_aktif, c.ada_data_manusia, c.ada_data_hewan, c.ada_data_lingkungan,
                         s.get_status_display() if s and c.skor >= 2 else "", s.catatan if s and c.skor >= 2 else "",
                         " | ".join(c.alasan.get("manusia", [])), " | ".join(c.alasan.get("hewan", [])),
                         " | ".join(c.alasan.get("lingkungan", [])), c.konteks_aktif,
                         " | ".join(c.alasan.get("konteks", [])), teks_lisensi])
    awalan = {"publik": "", "sintetis": "DATA_CONTOH_SINTETIS_", "gabungan": "GABUNGAN_PUBLIK_SINTETIS_"}[mode]
    nama = f"{awalan}sinyal_{jenis}_{date.today():%Y%m%d}"
    judul = (f"SINYAL ILI/SARI - ekspor {jenis} {date.today():%d-%m-%Y} - mode data: {LABEL_MODE[mode]}"
             + {"publik": "", "sintetis": " (DATA CONTOH SINTETIS, bukan data nyata)",
                "gabungan": " (berisi data publik + data contoh sintetis)"}[mode]
             + ". Lihat lembar 'Sumber dan lisensi' sebelum memakai/mempublikasikan.")
    catat(request, "ekspor", nama, {"format": fmt, "jenis": jenis, "baris": len(rows), "mode": mode})
    return _tulis(fmt, nama, header, rows, judul, lisensi)


# ---------------------------------------------------------------- Audit
@login_required
@wajib_izin("lihat_audit")
def audit(request):
    qs = AuditLog.objects.select_related("pengguna")
    aksi = request.GET.get("aksi") or ""
    pengguna = request.GET.get("pengguna") or ""
    if aksi:
        qs = qs.filter(aksi=aksi)
    if pengguna:
        qs = qs.filter(pengguna__username=pengguna)
    potongan, hal = halamani(request, list(qs[:1000]), 50)
    return render(request, "surveilans/audit.html", {
        "log": potongan, "hal": hal, "f": request.GET, "aktif": "audit",
        "aksi_pilihan": sorted(AuditLog.objects.values_list("aksi", flat=True).distinct()),
        "pengguna_pilihan": sorted({u for u in AuditLog.objects.values_list("pengguna__username", flat=True).distinct() if u})})


def _konteks_prakiraan():
    """Isi halaman Prakiraan: protokol, metode, hasil uji, rujukan."""
    from .models import UjiPrakiraan
    from .prakiraan import metode as PM
    from .prakiraan import rujukan as PR
    uji = list(UjiPrakiraan.objects.order_by("sasaran", "kode", "model"))
    nasional = [u for u in uji if u.tingkat == "nasional"]
    provinsi = []
    for s in (x for x in PM.SASARAN if x["tingkat"] == "provinsi"):
        u = [x for x in uji if x.sasaran == s["kode"]]
        if u:
            provinsi.append({"label": s["label"], "n_wilayah": len({x.kode for x in u}),
                             "n_diuji": len({x.kode for x in u if x.n_pasangan}), "n_lolos": sum(1 for x in u if x.lolos)})
    prakiraan = {"metode": [{**m, "rujukan": [PR.RUJUKAN[k] for k in m["rujukan"]]} for m in PM.METODE], "syarat": PM.SYARAT,
                 "versi": PM.VERSI_PROTOKOL, "riwayat": PM.RIWAYAT_PROTOKOL, "sasaran": PM.SASARAN, "nasional": nasional,
                 "provinsi": provinsi, "tanggal_uji": uji[0].dibuat if uji else None,
                 "rujukan": list(PR.RUJUKAN.values()), "uji": PM}
    return prakiraan


@login_required
def prakiraan_uji(request):
    """JSON: prakiraan yang akan dibuat h minggu sebelumnya vs yang terjadi (uji retrospektif per minggu)."""
    from datetime import date

    from django.core.cache import cache

    from .models import UjiPrakiraan
    from .prakiraan import data as PD
    from .prakiraan import hindcast as HC
    from .prakiraan import metode as PM

    s = next((x for x in PM.SASARAN if x["tingkat"] == "nasional" and x["kode"] == request.GET.get("sasaran")), None)
    try:
        h = int(request.GET.get("h", 1))
    except ValueError:
        h = 0
    if s is None or h not in PM.HORIZON or mode_aktif(request) == "sintetis":
        return JsonResponse({"galat": "Sasaran atau horizon tidak dikenal."}, status=400)
    seri = PD.muat_seri(s["sumber"], s["tingkat"], s["indikator"], "IDN")
    if not seri:
        return JsonResponse({"galat": "Belum ada data untuk sasaran ini."}, status=404)
    # model: yang dipakai untuk prakiraan tampil (WIS terkecil di antara yang lolos); bila tak ada, kandidat dengan WIS terkecil
    uji = list(UjiPrakiraan.objects.filter(sasaran=s["kode"], kode="IDN", model__in=PM.kandidat(), wis__isnull=False).order_by("wis"))
    pilih = next((u for u in uji if u.lolos), uji[0] if uji else None)
    model = pilih.model if pilih else "ses"
    kunci = f"hindcast:{PM.VERSI_PROTOKOL}:{s['kode']}:{model}:{h}:{max(seri)}:{len(seri)}:{sum(seri.values()):.0f}"
    hasil = cache.get(kunci)
    if hasil is None:
        baris = HC.deret_hindcast(seri, model, h)
        batas = max(seri) - 7 * PM.UJI_ASAL_TERAKHIR_MINGGU
        lolos = bool(pilih and pilih.lolos) and h in _horizon_tampil(pilih)
        hasil = {"sasaran": s["label"], "model": PM.metode(model)["nama"], "h": h, "lolos": lolos,
                 "x": [date.fromordinal(b["o"]).isoformat() for b in baris],
                 **{k: [round(b[k], 1) for b in baris] for k in ("y", "median", "b80", "a80")},
                 "dua_tahun": HC.ringkas([b for b in baris if b["o"] > batas]), "semua": HC.ringkas(baris)}
        cache.set(kunci, hasil, 3600)
    return JsonResponse(hasil)


def _horizon_tampil(u):
    """Horizon yang lolos protokol untuk hasil uji tersimpan."""
    from .prakiraan.evaluasi import horizon_lolos
    r = {"n": u.n_pasangan, "cakupan80": u.cakupan80, "per_horizon": {int(k): v for k, v in u.per_horizon.items()}}
    return horizon_lolos(r, u.model)


@login_required
def prakiraan_halaman(request):
    mode = mode_aktif(request)
    from .models import SeriKonteks
    kode_geo = {kode[:2] for kode in Wilayah.objects.values_list("kode", flat=True)}
    daerah = sorted(SeriKonteks.objects.filter(
        sumber_id="skdr_pdf", tingkat="provinsi", is_sintetis=False,
        indikator__in=("skdr_ili", "skdr_pneumonia")).values_list("kode", "nama").distinct())
    daerah = [{"kode": kode, "nama": nama} for kode, nama in daerah if kode in kode_geo]
    return render(request, "surveilans/prakiraan.html", {
        "prakiraan": _konteks_prakiraan(), "aktif": "prakiraan", "daerah": daerah,
        "panel": K.panel_nasional(104) if mode != "sintetis" else None})


@login_required
def prakiraan_provinsi(request, kode):
    """Observed SKDR series and forecasts that passed the stored province evaluation."""
    from .models import Prakiraan, UjiPrakiraan
    if len(kode) != 2 or not kode.isdigit() or mode_aktif(request) == "sintetis":
        raise Http404
    tren = K.tren_provinsi(kode, 104)
    if tren is None:
        raise Http404
    hasil = {}
    for sasaran, indikator in (("provinsi_ili", "skdr_ili"), ("provinsi_pneumonia", "skdr_pneumonia")):
        lolos = UjiPrakiraan.objects.filter(sasaran=sasaran, kode=kode, lolos=True).values_list("model", flat=True)
        rows = list(Prakiraan.objects.filter(sasaran=sasaran, kode=kode, model__in=lolos)
                    .order_by("-batas_tahun", "-batas_minggu", "horizon"))
        if not rows:
            continue
        latest = rows[0]
        rows = [r for r in rows if (r.batas_tahun, r.batas_minggu, r.model) ==
                (latest.batas_tahun, latest.batas_minggu, latest.model)]
        hasil[indikator] = {
            "x": [date.fromisocalendar(r.tahun, r.minggu, 1).isoformat() for r in rows],
            "median": [r.median for r in rows], "b80": [r.bawah80 for r in rows],
            "a80": [r.atas80 for r in rows], "b50": [r.bawah50 for r in rows],
            "a50": [r.atas50 for r in rows], "horizon": [r.horizon for r in rows],
            "model": latest.model, "batas": f"{latest.batas_tahun}-W{latest.batas_minggu:02d}"}
    return JsonResponse({"kode": kode, "tren": tren, "prakiraan": hasil})


@login_required
def tentang(request):
    ada = any(m.objects.filter(is_sintetis=True).exists() for m in (DataManusia, DataHewan, DataLingkungan))
    from . import aturan as AT
    from . import kamus as KM
    context = {
        "aturan": AT.aturan_terpakai(triangulasi), "rujukan_belum": AT.rujukan_belum(),
        "definisi_sinyal": AT.DEFINISI_SINYAL, "jenis_sinyal": [(k, v[0], v[1]) for k, v in AT.JENIS_SINYAL.items()],
        "glosarium": KM.GLOSARIUM, "kamus": KM.KAMUS, "kesenjangan": AT.KESENJANGAN,
        "aktif": "tentang", "t": triangulasi, "ada_sintetis": ada, "relevan": settings.PENYAKIT_HEWAN_RELEVAN,
        "konteks_masuk_skor": settings.KONTEKS_MASUK_SKOR, "sitasi": K.SITASI, "lisensi": K.LISENSI}
    if request.LANGUAGE_CODE == "en":
        from .methods_english import localize
        context = localize(context, triangulasi)
    return render(request, "surveilans/tentang.html", context)


# ---------------------------------------------------------------- Mode data & sumber publik
@login_required
@require_POST
def ganti_mode(request):
    from django.utils.http import url_has_allowed_host_and_scheme
    from .mode import pilihan_mode
    m = request.POST.get("mode")
    if m in pilihan_mode(request):
        request.session["mode_data"] = m
    nxt = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        nxt = "/"
    return redirect(nxt)


@login_required
def sumber_publik(request):
    from .konektor import KONEKTOR
    from .management.commands.tarik_data_publik import URUTAN
    from .konektor.dasar import bersihkan_tarikan_basi
    from .models import ArsipSumber, TarikanData
    from .kesehatan import kesehatan_konektor
    from .models import SumberData
    izin_sumber = {s.kode: s for s in SumberData.objects.all()}
    bersihkan_tarikan_basi()
    baris = []
    for kode in URUTAN:
        k = KONEKTOR[kode]
        tr = list(TarikanData.objects.filter(konektor=kode).order_by("-mulai")[:5])
        selesai = next((t for t in tr if t.status != "berjalan"), None)
        baris.append({"k": k, "terakhir": tr[0] if tr else None, "selesai": selesai, "riwayat": tr, "kesehatan": kesehatan_konektor(kode), "izin": izin_sumber.get(k.sumber_data),
                      "tersimpan": _baris_tersimpan(kode),
                      "berjalan": any(t.status == "berjalan" for t in tr),
                      "arsip": ArsipSumber.objects.filter(konektor=kode).count()})
    return render(request, "surveilans/sumber_publik.html", {
        "baris": baris, "aktif": "sumber", "relevan": settings.PENYAKIT_HEWAN_RELEVAN,
        "provinsi": settings.KONEKTOR_PROVINSI})


def _baris_tersimpan(kode):
    """Jumlah baris data publik asli yang kini tersimpan di DB untuk konektor ini (semua tarikan)."""
    from .models import KejadianHewanBulanan, SeriKonteks
    if kode in ("who_fluid", "who_flunet", "skdr_pdf"):
        return SeriKonteks.objects.filter(sumber_id=kode, is_sintetis=False).count()
    if kode in ("worldpop", "worldpop_ppp"):
        from .models import PendudukWilayah
        return PendudukWilayah.objects.count()
    if kode in ("firms", "firms_viirs"):
        from .models import TitikPanasMingguan
        return TitikPanasMingguan.objects.count()
    if kode == "chirps":
        from .konektor.chirps import kode_sumber
        kode = kode_sumber()
    if kode == "pkh_sitrep":
        return KejadianHewanBulanan.objects.filter(is_sintetis=False).count()
    if kode in ("openaq_pm25", "open_meteo_cams"):
        from .models import UdaraMingguan
        return UdaraMingguan.objects.filter(stasiun__sumber_id=kode).count()
    if kode in ("sentinel_pkm", "sentinel_rs"):
        return DataManusia.objects.filter(sumber_id=kode, is_sintetis=False).count()
    return DataLingkungan.objects.filter(sumber_id=kode, is_sintetis=False).count()


@login_required
@require_POST
@wajib_izin("tarik_data_publik")
def tarik_sekarang(request):
    import subprocess
    import sys
    from datetime import timedelta

    from django.utils import timezone

    from .konektor import KONEKTOR
    from .models import TarikanData
    from .konektor.dasar import bersihkan_tarikan_basi
    bersihkan_tarikan_basi()
    if settings.DB_PERAN == "sintetis":
        messages.error(request, "Basis data ini khusus DATA CONTOH/SINTETIS; data publik asli ditarik ke "
                                "DATA_NYATA_publik.sqlite3 (JALANKAN_DASHBOARD.bat).")
        return redirect("sumber_publik")
    kode = request.POST.get("konektor")
    daftar = list(KONEKTOR) if kode == "semua" else [kode]
    if any(k not in KONEKTOR for k in daftar):
        return HttpResponse("Konektor tidak dikenal", status=400)
    batas = timezone.now() - timedelta(hours=6)
    sibuk = set(TarikanData.objects.filter(konektor__in=daftar, status="berjalan", mulai__gte=batas)
                .values_list("konektor", flat=True))
    daftar = [k for k in daftar if k not in sibuk]
    if not daftar:
        messages.warning(request, "Pengambilan data untuk konektor ini masih berjalan.")
        return redirect("sumber_publik")
    pemicu = f"pengguna:{request.user.username}"
    ids = [TarikanData.objects.create(konektor=k, pemicu=pemicu).pk for k in daftar]
    cmd = [sys.executable, str(settings.BASE_DIR / "manage.py"), "tarik_data_publik", "--sumber", *daftar,
           "--pemicu", pemicu, "--pengguna", request.user.username, "--tarikan", *map(str, ids)]
    from pathlib import Path
    akar = Path(settings.MEDIA_ROOT)
    akar.mkdir(parents=True, exist_ok=True)
    log = open(akar / "tarik_data_publik.log", "ab")
    kw = {"start_new_session": True}
    if sys.platform == "win32":   # proses terlepas dari jendela konsol dashboard
        kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS}
    subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, cwd=settings.BASE_DIR, **kw)
    catat(request, "tarik_data_publik_diminta", ", ".join(daftar), {"tarikan": ids, "lewati_sedang_berjalan": sorted(sibuk)})
    messages.success(request, f"Pengambilan data dimulai di latar belakang: {', '.join(daftar)}. "
                              "Muat ulang halaman ini untuk melihat status; sinyal dihitung ulang setelah selesai.")
    return redirect("sumber_publik")


# ---------------------------------------------------------------- Unggah format bebas
from .format_bebas import layanan as fb  # noqa: E402
from .format_bebas.harmonisasi import FORMAT as FORMAT_BEBAS  # noqa: E402
from .format_bebas.kolom import opsi_field  # noqa: E402
from .format_bebas.pembaca import KesalahanBaca  # noqa: E402
from .format_bebas.wilayah import referensi  # noqa: E402
from .models import BerkasAsli  # noqa: E402

EKSTENSI_BEBAS = (".csv", ".txt", ".xlsx", ".xlsm", ".xls")


@login_required
@wajib_izin("unggah")
def unggah_bebas(request):
    if request.method == "POST":
        f = request.FILES.get("file")
        sumber = request.POST.get("sumber") or "otomatis"
        tahun = request.POST.get("tahun_default") or ""
        if not f:
            messages.error(request, "Pilih file.")
        elif not f.name.lower().endswith(EKSTENSI_BEBAS):
            messages.error(request, "Format tidak didukung. Gunakan .csv, .xlsx, atau .xls.")
        elif f.size > settings.MAX_UPLOAD_BYTES_BEBAS:
            messages.error(request, "File terlalu besar (maks. 10 MB).")
        elif sumber != "otomatis" and sumber not in SUMBER:
            messages.error(request, "Sumber tidak dikenal.")
        else:
            isi = f.read()
            try:
                tabel = fb.baca_berkas(f.name, isi)
            except KesalahanBaca as e:
                messages.error(request, str(e))
                return redirect("unggah_bebas")
            b = fb.simpan_berkas(f.name, isi, request.user, sumber, int(tahun) if tahun.isdigit() else None)
            try:
                hasil = fb.jalankan(b, tabel)
            except (KesalahanBaca, ValueError) as e:
                messages.error(request, f"File tidak dapat dianalisis: {e}")
                catat(request, "format_bebas_gagal", f.name, {"sha256": b.sha256, "error": str(e)})
                return redirect("unggah_bebas")
            catat(request, "format_bebas_unggah", f"Berkas #{b.pk} {b.nama_file}", {
                "sha256": b.sha256, "ukuran": b.ukuran, "sidik": hasil["sidik"],
                "format_dikenali": bool(hasil["pemetaan_format"]), "sheet": hasil["sheet"],
                "tebakan": {k["nama"]: [k["field"], k["keyakinan"], k["metode"]] for k in hasil["kolom"] if k["field"]},
            })
            return redirect("berkas_detail", pk=b.pk)
    return render(request, "surveilans/unggah_bebas.html", {
        "sumber": SUMBER, "aktif": "unggah",
        "riwayat": BerkasAsli.objects.select_related("pengunggah", "pemetaan_format")[:15]})


def _opsi_dari_post(request, b, hasil_lama):
    p = request.POST
    opsi = dict(b.opsi or {})
    if p.get("sheet") and p["sheet"] != opsi.get("sheet", hasil_lama["sheet"]):
        opsi = {"sheet": p["sheet"]}  # ganti sheet: mulai ulang deteksi header & pemetaan
        return opsi, {"sheet": p["sheet"]}
    ubah = {}
    for k in ("baris_header", "n_header", "format", "ukuran_lebar"):
        v = p.get(k)
        if v not in (None, "") and str(v) != str(hasil_lama.get(k)):
            opsi[k] = v
            ubah[k] = [hasil_lama.get(k), v]
    if "baris_header" in ubah:
        opsi.pop("pemetaan", None)
        if "n_header" not in ubah:
            opsi.pop("n_header", None)
        return opsi, ubah
    peta_lama = {k["kunci"]: k["field"] for k in hasil_lama["kolom"] if not k["minggu"]}
    peta_baru = {}
    for kunci, lama in peta_lama.items():
        v = p.get(f"map__{kunci}")
        if v is not None:
            peta_baru[kunci] = v
            if v != lama:
                ubah.setdefault("kolom", {})[kunci] = [lama, v]
    if ubah.get("kolom") or opsi.get("pemetaan"):
        opsi["pemetaan"] = peta_baru
    wm = dict(opsi.get("wilayah_manual") or {})
    for i in range(200):
        raw = p.get(f"wil_nama__{i}")
        if raw is None:
            break
        v = p.get(f"wil_kode__{i}", "-")
        if v != "-":
            wm[raw] = "" if v == "abaikan" else v
            ubah.setdefault("wilayah", {})[raw] = v
    opsi["wilayah_manual"] = wm
    return opsi, ubah


@login_required
@wajib_izin("unggah")
def berkas_detail(request, pk):
    b = get_object_or_404(BerkasAsli.objects.select_related("pemetaan_format", "pengunggah"), pk=pk)
    try:
        tabel = fb.baca_tabel(b)
        hasil = fb.jalankan(b, tabel)
    except (KesalahanBaca, ValueError, FileNotFoundError) as e:
        messages.error(request, f"File tidak dapat dianalisis: {e}")
        return redirect("unggah_bebas")
    if request.method == "POST":
        sumber = request.POST.get("sumber")
        tahun = request.POST.get("tahun_default", "")
        opsi, ubah = _opsi_dari_post(request, b, hasil)
        if sumber and sumber != b.sumber_pilihan and (sumber == "otomatis" or sumber in SUMBER):
            ubah["sumber"] = [b.sumber_pilihan, sumber]
            b.sumber_pilihan = sumber
        if tahun.isdigit() and int(tahun) != b.tahun_default:
            ubah["tahun_default"] = [b.tahun_default, int(tahun)]
            b.tahun_default = int(tahun)
        b.opsi = opsi
        b.save(update_fields=["opsi", "sumber_pilihan", "tahun_default"])
        if ubah:
            catat(request, "format_bebas_koreksi", f"Berkas #{b.pk} {b.nama_file}", {"perubahan": ubah})
        if request.POST.get("aksi") == "konfirmasi":
            u, h = fb.konfirmasi(b, request.user, request)
            messages.success(request, f"Pemetaan disimpan untuk format ini (sidik {h['sidik'][:10]}…). "
                                      f"{len(h['kanonik'])} baris kanonik dikirim ke validasi.")
            return redirect("unggahan_detail", pk=u.pk)
        return redirect("berkas_detail", pk=b.pk)
    ref = [(r["kode"], ("Kab. " if r["jenis"] == "Kabupaten" else "Kota ") + r["nama"] + f" ({r['kode']})")
           for r in referensi()]
    rendah = sum(1 for k in hasil["kolom"] if k["rendah"])
    return render(request, "surveilans/berkas.html", {
        "b": b, "h": hasil, "opsi_field": opsi_field(), "format_pilihan": FORMAT_BEBAS, "sumber": SUMBER,
        "sampel": hasil["kanonik"][:10], "referensi": ref, "rendah": rendah, "aktif": "unggah",
        "dikenali": hasil["pemetaan_format"] is not None and not (b.opsi or {}).get("pemetaan"),
        "belum": list(hasil["belum_cocok"].items()),
        "ukuran_pilihan": [(f, f) for f in hasil["header_kanonik"][3:] if f != "spesies"],
        "unggahan": b.unggahan.all()[:5],
    })


@login_required
@wajib_izin("unduh_berkas_asli")
def berkas_unduh(request, pk):
    b = get_object_or_404(BerkasAsli, pk=pk)
    catat(request, "berkas_asli_unduh", f"Berkas #{b.pk} {b.nama_file}", {"sha256": b.sha256})
    return FileResponse(b.berkas.open("rb"), as_attachment=True, filename=b.nama_file)
