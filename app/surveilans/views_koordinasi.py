"""Tampilan koordinasi lintas sektor (notifikasi antar sektor) di tingkat kab/kota."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import koordinasi as KO
from .audit import catat
from .models import Notifikasi, Sinyal, Wilayah
from .peran import bisa_analisis

TENGGAT_JAM = (24, 48, 72)


@login_required
def setelah_masuk(request):
    """Halaman awal setelah login: pengguna sektor ke kotak masuk, selainnya ke beranda."""
    if KO.profil(request.user) and not bisa_analisis(request.user):
        return redirect("koordinasi")
    return redirect("beranda")


@login_required
@require_POST
def notifikasi_kirim(request, pk):
    s = get_object_or_404(Sinyal.objects.select_related("wilayah"), pk=pk)
    if not KO.bisa_kirim(request.user, s.wilayah_id):
        raise PermissionDenied("Anda tidak berwenang mengirim notifikasi untuk kab/kota ini.")
    dari = KO.domain_pengirim(request.user, request.POST.get("dari"))
    ke = [d for d in request.POST.getlist("ke") if d in KO.DOMAIN and d != dari]
    terlihat = (request.POST.get("terlihat") or "").strip()
    diminta = (request.POST.get("diminta") or "").strip()
    if terlihat or diminta:      # pesan terstruktur: apa yang terlihat dan apa yang diminta
        pesan = f"Yang terlihat: {terlihat or '-'}\nYang diminta: {diminta or '-'}"[:1000]
        lengkap = bool(terlihat and diminta)
    else:                        # kompatibel dengan pengiriman satu kolom pesan
        pesan = (request.POST.get("pesan") or "").strip()[:1000]
        lengkap = bool(pesan)
    try:
        jam = int(request.POST.get("tenggat_jam", 48))
    except ValueError:
        jam = 48
    jam = jam if jam in TENGGAT_JAM else 48
    nxt = request.POST.get("next") or ""
    tujuan = nxt if nxt.startswith("/") and not nxt.startswith("//") else "sinyal"
    if not dari or not ke or not lengkap:
        messages.error(request, "Lengkapi sektor asal, minimal satu sektor tujuan, apa yang terlihat, dan apa yang diminta.")
        return redirect(tujuan)
    tenggat = timezone.now() + timedelta(hours=jam)
    n = 0
    for d in ke:
        if Notifikasi.objects.filter(sinyal=s, dari_domain=dari, ke_domain=d, status="baru").exists():
            continue   # sudah ada yang belum dibaca: jangan menggandakan
        Notifikasi.objects.create(sinyal=s, wilayah=s.wilayah, dari_domain=dari, ke_domain=d, pesan=pesan,
                                  dibuat_oleh=request.user, tenggat=tenggat)
        catat(request, "kirim_notifikasi", f"{s.wilayah_id} {s.tahun}-W{s.minggu:02d} {dari}->{d}",
              {"pesan": pesan, "tenggat_jam": jam})
        n += 1
    messages.success(request, f"{n} notifikasi terkirim ke {s.wilayah.nama}, tenggat {jam} jam." if n else
                     "Notifikasi serupa belum dibaca; tidak dikirim ulang.")
    return redirect(tujuan)


@login_required
@require_POST
def pesan_baru(request):
    """Pesan manual antarsektor di satu kab/kota, tanpa harus ada sinyal. Hierarki daerah berlaku: hanya untuk wilayah dalam cakupan pengirim."""
    if not (bisa_analisis(request.user) or KO.profil(request.user)):
        raise PermissionDenied("Akun Anda belum terdaftar pada sektor koordinasi.")
    w = Wilayah.objects.filter(kode=request.POST.get("wilayah", "")).first()
    if w is None:
        messages.error(request, "Pilih kab/kota tujuan.")
        return redirect("koordinasi")
    if not KO.bisa_kirim(request.user, w.kode):
        raise PermissionDenied("Kab/kota ini di luar cakupan Anda.")
    dari = KO.domain_pengirim(request.user, request.POST.get("dari"))
    ke = [d for d in dict.fromkeys(request.POST.getlist("ke")) if d in KO.DOMAIN and d != dari]
    terlihat = (request.POST.get("terlihat") or "").strip()[:480]
    diminta = (request.POST.get("diminta") or "").strip()[:480]
    try:
        jam = int(request.POST.get("tenggat_jam", 48))
    except ValueError:
        jam = 48
    jam = jam if jam in TENGGAT_JAM else 48
    if not dari or not ke or not terlihat or not diminta:
        messages.error(request, "Lengkapi sektor asal, minimal satu sektor tujuan yang berbeda, apa yang terlihat, dan apa yang diminta.")
        return redirect("koordinasi")
    pesan = f"Yang terlihat: {terlihat}\nYang diminta: {diminta}"
    tenggat = timezone.now() + timedelta(hours=jam)
    n = 0
    for d in ke:
        if Notifikasi.objects.filter(sinyal__isnull=True, wilayah=w, dari_domain=dari, ke_domain=d, status="baru", pesan=pesan).exists():
            continue
        Notifikasi.objects.create(sinyal=None, wilayah=w, dari_domain=dari, ke_domain=d, pesan=pesan, dibuat_oleh=request.user, tenggat=tenggat)
        catat(request, "kirim_pesan_manual", f"{w.kode} {dari}->{d}", {"pesan": pesan, "tenggat_jam": jam})
        n += 1
    messages.success(request, f"{n} pesan terkirim untuk {w.nama}, tenggat {jam} jam." if n else "Pesan yang sama belum dibaca; tidak dikirim ulang.")
    return redirect("koordinasi")


def _wilayah_kirim(user):
    """Kab/kota yang boleh dituju pesan baru: seluruh wilayah untuk analis dan cakupan nasional, selain itu cakupan hierarkis pengguna."""
    kode = KO.lingkup_pengguna(user)
    qs = Wilayah.objects.order_by("provinsi", "nama")
    return qs if kode is None else qs.filter(kode__in=kode)


@login_required
def koordinasi(request):
    if not (bisa_analisis(request.user) or KO.profil(request.user)):
        raise PermissionDenied("Akun Anda belum terdaftar pada sektor koordinasi.")
    keluar = request.GET.get("tab") == "keluar"
    qs = KO.qs_keluar(request.user) if keluar else KO.qs_masuk(request.user)
    sekarang = timezone.now()
    semua = list(qs.values_list("status", "tenggat"))
    ringkas = {"baru": sum(1 for s, _ in semua if s == "baru"), "dibaca": sum(1 for s, _ in semua if s == "dibaca"),
               "ditanggapi": sum(1 for s, _ in semua if s == "ditanggapi"), "selesai": sum(1 for s, _ in semua if s == "selesai"),
               "lewat": sum(1 for s, t in semua if s in ("baru", "dibaca") and t and t < sekarang)}
    if request.GET.get("wilayah"):
        qs = qs.filter(wilayah_id=request.GET["wilayah"])
    st = request.GET.get("status")
    if st == "lewat":
        qs = qs.filter(status__in=("baru", "dibaca"), tenggat__lt=sekarang)
    elif st in dict(Notifikasi.STATUS):
        qs = qs.filter(status=st)
    return render(request, "surveilans/koordinasi.html", {
        "baris": qs[:200], "ringkas": ringkas, "keluar": keluar, "f": request.GET, "aktif": "koordinasi",
        "status_pilihan": Notifikasi.STATUS,
        "wilayah": Wilayah.objects.filter(kode__in=Notifikasi.objects.values("wilayah_id")),
        "profil": KO.profil(request.user), "bisa_pesan": True, "pilih_asal": KO.profil(request.user) is None,
        "domain_pilihan": list(KO.DOMAIN.items()), "wilayah_kirim": _wilayah_kirim(request.user)})


@login_required
@require_POST
def notifikasi_tanggapi(request, pk):
    n = get_object_or_404(Notifikasi, pk=pk)
    aksi = request.POST.get("aksi")
    if aksi not in ("dibaca", "ditanggapi", "selesai"):
        return HttpResponse("Aksi tidak valid", status=400)
    if aksi == "selesai":   # penerima, pengirim, atau analis boleh menutup
        izin = KO.bisa_terima(request.user, n) or n.dibuat_oleh_id == request.user.pk or bisa_analisis(request.user)
    else:
        izin = KO.bisa_terima(request.user, n)
    if not izin:
        raise PermissionDenied("Notifikasi ini bukan untuk sektor atau kab/kota Anda.")
    teks = (request.POST.get("tanggapan") or "").strip()[:1000]
    if aksi == "ditanggapi" and not teks:
        messages.error(request, "Tulis tanggapan terlebih dahulu.")
        return redirect("koordinasi")
    if aksi == "dibaca" and n.status == "baru":
        n.status = "dibaca"
    elif aksi == "ditanggapi":
        n.status, n.tanggapan = "ditanggapi", teks
        n.ditanggapi_oleh, n.waktu_tanggapan = request.user, timezone.now()
    elif aksi == "selesai":
        n.status = "selesai"
    n.save()
    catat(request, "tanggapi_notifikasi", f"{n.wilayah_id} #{n.pk}", {"aksi": aksi, "tanggapan": teks})
    return redirect("koordinasi")
