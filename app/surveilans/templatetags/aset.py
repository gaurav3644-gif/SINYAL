"""Gambar banner halaman: memakai gambar khusus bila file-nya ada, selain itu gambar pengganti dari halaman yang mirip."""
from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()

# halaman (nilai `aktif`) -> nama berkas berurutan (tanpa .webp) di static/surveilans/img/header/; yang pertama ada yang dipakai
GAMBAR_HEADER = {
    "peta": ["peta-triangulasi"], "sinyal": ["daftar-temuan", "daftar-sinyal"],
    "tinjauan": ["tinjauan-mingguan", "koordinasi-lintas-sektor"], "koordinasi": ["koordinasi-lintas-sektor"],
    "kelengkapan": ["kelengkapan-pelaporan"], "unggah": ["unggah-data"], "sumber": ["sumber-data-publik"],
    "ekspor": ["ekspor"], "audit": ["audit-log"], "tentang": ["metode-triangulasi"],
    "prakiraan": ["prakiraan", "metode-triangulasi"], "kinerja": ["kinerja-sistem", "metode-triangulasi"],
    "akses": ["hak-akses", "audit-log"],
}


@register.simple_tag
def gambar_header(aktif):
    for nama in GAMBAR_HEADER.get(aktif, []):
        jalur = f"surveilans/img/header/{nama}.webp"
        if finders.find(jalur):
            return static(jalur)
    return ""
