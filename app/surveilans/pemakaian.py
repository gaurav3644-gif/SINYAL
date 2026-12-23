"""Hitungan pemakaian halaman yang anonim (tanpa pengguna, IP, atau parameter)."""
from datetime import timedelta

from django.db import DatabaseError
from django.db.models import F, Sum
from django.utils import timezone

HALAMAN = {"peta": "Peta sinyal", "tinjauan": "Tinjauan temuan (minggu ini)", "sinyal": "Tinjauan temuan (semua minggu)",
           "koordinasi": "Koordinasi", "unggah": "Unggah data", "kelengkapan": "Kualitas data (kelengkapan)",
           "sumber_publik": "Kualitas data (sumber publik)", "tentang": "Metode", "prakiraan": "Prakiraan",
           "ekspor": "Ekspor", "kinerja": "Evaluasi surveilans", "audit": "Log audit", "akses": "Hak akses", "wilayah": "Detail wilayah"}


class PemakaianMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        r = self.get_response(request)
        try:
            m = getattr(request, "resolver_match", None)
            if (m and request.method == "GET" and r.status_code == 200 and request.user.is_authenticated
                    and m.url_name in HALAMAN and not request.headers.get("HX-Request") and request.GET.get("format") != "csv"):
                from .models import PemakaianHalaman
                hari = timezone.localdate()
                n = PemakaianHalaman.objects.filter(tanggal=hari, halaman=m.url_name).update(jumlah=F("jumlah") + 1)
                if not n:
                    PemakaianHalaman.objects.get_or_create(tanggal=hari, halaman=m.url_name, defaults={"jumlah": 0})
                    PemakaianHalaman.objects.filter(tanggal=hari, halaman=m.url_name).update(jumlah=F("jumlah") + 1)
        except DatabaseError:
            pass   # pencatatan pemakaian tidak boleh mengganggu halaman
        return r


def ringkas(hari=30):
    """[(nama halaman, jumlah kunjungan)] dalam `hari` hari terakhir, semua halaman termasuk yang nol (menu tak terpakai terlihat)."""
    from .models import PemakaianHalaman
    awal = timezone.localdate() - timedelta(days=hari)
    d = dict(PemakaianHalaman.objects.filter(tanggal__gt=awal).values_list("halaman").annotate(n=Sum("jumlah")))
    return sorted(((HALAMAN[k], d.get(k, 0)) for k in HALAMAN), key=lambda x: -x[1])
