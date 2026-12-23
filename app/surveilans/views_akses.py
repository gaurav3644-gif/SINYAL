"""Ikhtisar hak akses: siapa memegang peran, sektor, cakupan wilayah, dan izin apa (hanya untuk pemegang izin kelola_akses)."""
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.shortcuts import render

from . import koordinasi as KO
from .models import Wilayah
from .peran import IZIN, PAKET_PERAN, izin_efektif, wajib_izin


@login_required
@wajib_izin("kelola_akses")
def akses(request):
    total = Wilayah.objects.count()
    baris = []
    for u in User.objects.order_by("username").prefetch_related("groups"):
        p = KO.profil(u)
        if u.is_superuser:
            cakupan = "semua kab/kota"
        elif p:
            c = KO._cakupan(p)
            cakupan = "semua kab/kota" if not c else ("tidak ada yang cocok dengan master wilayah" if c == {"-"} else
                                                      f"{len(c)} dari {total} kab/kota")
        else:
            cakupan = "semua kab/kota (baca saja)"
        baris.append({"u": u, "peran": "Admin (superuser)" if u.is_superuser else ", ".join(g.name for g in u.groups.all()) or "-",
                      "sektor": p.get_domain_display() if p else "-", "provinsi": (p.provinsi_kode if p else "") or "",
                      "cakupan": cakupan, "izin": sorted(izin_efektif(u))})
    paket = [(peran, sorted(izin)) for peran, izin in PAKET_PERAN.items()]
    return render(request, "surveilans/akses.html", {"baris": baris, "izin": IZIN, "paket": paket, "aktif": "akses"})
