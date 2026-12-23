"""Halaman Evaluasi surveilans menurut model logika: masukan, aktivitas, keluaran, hasil, dampak."""
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from . import pemakaian
from .kinerja import kinerja


@login_required
def kinerja_sistem(request):
    return render(request, "surveilans/kinerja.html", {**kinerja(), "pemakaian": pemakaian.ringkas(30), "aktif": "kinerja"})
