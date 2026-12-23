from .mode import LABEL_MODE, mode_aktif, pilihan_mode
from . import koordinasi as KO
from .models import LAPISAN_CHOICES
from .peran import bisa_analisis, bisa_unggah, izin_efektif


def basemap(request):
    from django.conf import settings
    return {"basemap": {"url": settings.BASEMAP_URL if settings.BASEMAP_AKTIF else "",
                        "atribusi": settings.BASEMAP_ATTRIBUTION}}


def kesehatan(request):
    """Spanduk kesehatan data: sumber yang 'perlu perhatian'. Tidak boleh pernah merusak halaman."""
    if not request.user.is_authenticated:
        return {}
    try:
        from . import kesehatan as KS
        return {"kesehatan_spanduk": KS.spanduk()}
    except Exception:  # noqa: BLE001
        return {"kesehatan_spanduk": []}


def peran(request):
    u = request.user
    if not u.is_authenticated:
        return {}
    return {
        "bisa_unggah": bisa_unggah(u),
        "bisa_analisis": bisa_analisis(u),
        "izin_saya": sorted(izin_efektif(u)),
        "bisa_audit": "lihat_audit" in izin_efektif(u),
        "bisa_ubah_status": "ubah_status_sinyal" in izin_efektif(u),
        "bisa_unduh_asli": "unduh_berkas_asli" in izin_efektif(u),
        "bisa_tarik_data": "tarik_data_publik" in izin_efektif(u),
        "bisa_kelola_akses": "kelola_akses" in izin_efektif(u),
        "nama_peran": "Superuser" if u.is_superuser else ", ".join(u.groups.values_list("name", flat=True)) or "-",
        "bisa_koordinasi": bisa_analisis(u) or KO.profil(u) is not None,
        "n_notif_baru": KO.jumlah_baru(u),
        "domain_pilihan": LAPISAN_CHOICES,
        "mode_data": mode_aktif(request),
        "mode_pilihan": [(m, LABEL_MODE[m]) for m in pilihan_mode(request)],
        "label_mode": LABEL_MODE.get(mode_aktif(request)),
    }
