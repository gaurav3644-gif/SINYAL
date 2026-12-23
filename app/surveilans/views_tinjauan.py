"""Tinjauan temuan: halaman rapat tinjauan lintas sektor, ekspor CSV, dan pencatatan keputusan."""
import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from . import tinjauan as TJ
from . import dukungan as D
from .audit import catat
from .mode import mode_aktif
from . import koordinasi as KO
from .models import KomentarTemuan, Sinyal, TinjauanMingguan
from .peran import bisa_analisis, punya_izin, wajib_izin


def _minggu(request, mode):
    try:
        return int(request.GET["tahun"]), int(request.GET["minggu"])
    except (KeyError, ValueError):
        return TJ.minggu_bawaan(mode)


def _lingkup(request):
    """Hierarki daerah: nasional > provinsi > kab/kota. Pengguna yang ditugaskan ke wilayah tertentu hanya boleh
    mempersempit di dalam cakupannya; yang lain bebas memilih provinsi. Mengembalikan (kode_wilayah|None, kunci, label, pilihan)."""
    from .models import Wilayah
    saya = KO.lingkup_pengguna(request.user)
    prov = {}
    for k, n in Wilayah.objects.values_list("kode", "provinsi").order_by("provinsi"):
        if saya is None or k in saya:
            prov.setdefault(k[:2], n)
    pilihan = []
    if saya is not None:
        pilihan.append(("saya", "Cakupan saya (%d kab/kota)" % len(saya)))
    pilihan.append(("semua", "Semua kab/kota" if saya is None else "Semua (di luar cakupan: baca saja)"))
    if saya is None or len(prov) > 1:
        pilihan += [(f"prov:{k}", f"Provinsi {n}") for k, n in sorted(prov.items(), key=lambda x: x[1])]
    minta = request.GET.get("lingkup") or ("saya" if saya is not None else "semua")
    kunci = dict(pilihan)
    if minta not in kunci:
        minta = "saya" if saya is not None else "semua"
    if minta == "saya":
        kode = set(saya)
    elif minta.startswith("prov:"):
        kode = set(Wilayah.objects.filter(kode__startswith=minta[5:]).values_list("kode", flat=True))
        if saya is not None:
            kode &= saya
    else:
        kode = None
    return kode, minta, kunci[minta], pilihan


@login_required
def tinjauan(request):
    mode = mode_aktif(request)
    tahun, minggu = _minggu(request, mode)
    if tahun is None:
        return render(request, "surveilans/tinjauan.html", {"kosong": True, "aktif": "tinjauan"})
    kode_w, kunci_l, label_l, pilihan_l = _lingkup(request)
    data = TJ.susun(mode, tahun, minggu, kode_w)
    if request.GET.get("format") == "csv":
        r = HttpResponse(content_type="text/csv; charset=utf-8")
        r["Content-Disposition"] = f'attachment; filename="tinjauan_{data["label"]}.csv"'
        r.write("\ufeff")
        w = csv.writer(r)
        w.writerow(["kode", "kab_kota", "provinsi", "jumlah_sektor_bersinyal", "sektor", "tren", "sinyal", "status_tindak_lanjut",
                    "hasil_verifikasi", "notifikasi_belum_ditanggapi_lewat_tenggat"])
        for b in data["baris"]:
            sinyal = " | ".join(f"[{v['nama']}] {x['teks']}" + (f" [{x['kode']}]" if x["kode"] else "") for v in b["bukti"].values() for x in v["bukti"])
            w.writerow([b["kode"], b["nama"], b["provinsi"], b["jumlah"], "+".join(b["sektor"]), b["tren"], sinyal, b["status"], b["verifikasi"], b["notif"]["lewat"]])
        return r
    data["minggu_pilihan"] = TJ.daftar_minggu(mode)
    data.update({"lingkup": kunci_l, "lingkup_label": label_l, "lingkup_pilihan": pilihan_l, "tingkat": KO.tingkat_cakupan(request.user)})
    ringkasan = D.ringkasan_mingguan(mode, tahun, minggu, kode_w)
    data["ringkasan_teks"] = D.susun_teks(ringkasan, request.build_absolute_uri(reverse("peta")), lingkup=label_l)
    data["bisa_catat"] = punya_izin(request.user, "catat_tinjauan")
    data["bisa_ubah_status"] = punya_izin(request.user, "ubah_status_sinyal")
    data["pilih_asal"] = KO.profil(request.user) is None and bisa_analisis(request.user)
    data["domain_pilihan"] = list(KO.DOMAIN.items())
    for b in data["baris"]:
        b["bisa_kirim"] = bool(b["sinyal_pk"]) and KO.bisa_kirim(request.user, b["kode"]) and (bisa_analisis(request.user) or KO.profil(request.user) is not None)
    data["status_pilihan"], data["verifikasi_pilihan"] = Sinyal.STATUS, Sinyal.VERIFIKASI
    data["kembali"] = f"/tinjauan/?tahun={tahun}&minggu={minggu}&lingkup={kunci_l}"
    data["bisa_diskusi"] = bisa_analisis(request.user) or KO.profil(request.user) is not None
    data["aktif"] = "tinjauan"
    return render(request, "surveilans/tinjauan.html", data)


@login_required
def buletin(request):
    """Unduh buletin surveilans mingguan (.docx), mengikuti minggu, mode data, dan cakupan wilayah pengguna seperti halaman Tinjauan."""
    from django.urls import reverse

    from .mode import LABEL_MODE
    mode = mode_aktif(request)
    tahun, minggu = _minggu(request, mode)
    if tahun is None:
        raise Http404("Belum ada hasil perhitungan.")
    kode_w, _, label_l, _ = _lingkup(request)
    try:
        from . import buletin as BL
        isi = BL.bangun(mode, tahun, minggu, kode_w, label_l, request.user.get_username(), LABEL_MODE.get(mode, mode),
                        request.build_absolute_uri(reverse("peta")))
    except ImportError:
        messages.error(request, "Buletin memerlukan paket python-docx. Pasang dengan: pip install python-docx")
        return redirect(f"/tinjauan/?tahun={tahun}&minggu={minggu}")
    catat(request, "unduh_buletin", f"{tahun}-W{minggu:02d} ({mode})", {"lingkup": label_l})
    r = HttpResponse(isi, content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    r["Content-Disposition"] = f'attachment; filename="buletin_sinyal_{tahun}-W{minggu:02d}.docx"'
    return r


@login_required
@require_POST
@wajib_izin("catat_tinjauan")
def tinjauan_catat(request):
    mode = mode_aktif(request)
    try:
        tahun, minggu = int(request.POST["tahun"]), int(request.POST["minggu"])
    except (KeyError, ValueError):
        raise Http404 from None
    t, _ = TinjauanMingguan.objects.get_or_create(mode=mode, tahun=tahun, minggu=minggu)
    t.peserta = request.POST.get("peserta", "")[:300]
    t.catatan = request.POST.get("catatan", "")[:3000]
    t.keputusan = request.POST.get("keputusan", "")[:3000]
    t.diperbarui_oleh = request.user
    t.save()
    catat(request, "tinjauan_catat", f"{tahun}-W{minggu:02d} ({mode})", {"panjang_keputusan": len(t.keputusan)})
    messages.success(request, "Catatan dan keputusan tinjauan disimpan.")
    return redirect(f"/tinjauan/?tahun={tahun}&minggu={minggu}")


@login_required
@require_POST
def tinjauan_komentar(request):
    """Diskusi lintas sektor pada satu temuan. Boleh: analis, atau pengguna yang punya penugasan sektor (dan wilayahnya)."""
    sinyal = Sinyal.objects.filter(pk=request.POST.get("sinyal")).select_related("wilayah").first()
    if sinyal is None:
        raise Http404
    p = KO.profil(request.user)
    if not (bisa_analisis(request.user) or (p and KO.bisa_kirim(request.user, sinyal.wilayah_id))):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied("Hanya analis atau koordinator sektor untuk wilayah ini yang dapat berdiskusi pada temuan ini.")
    isi = (request.POST.get("isi") or "").strip()[:1000]
    if not isi:
        messages.error(request, "Isi diskusi tidak boleh kosong.")
    else:
        KomentarTemuan.objects.create(sinyal=sinyal, pengguna=request.user, domain=p.domain if p else "", isi=isi)
        catat(request, "komentar_temuan", f"{sinyal.wilayah_id} {sinyal.tahun}-W{sinyal.minggu:02d}", {"panjang": len(isi)})
    return redirect(f"/tinjauan/?tahun={sinyal.tahun}&minggu={sinyal.minggu}#t-{sinyal.wilayah_id}")
