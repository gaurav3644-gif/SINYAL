"""Mode data global: 'publik' (data asli), 'sintetis' (data contoh), 'gabungan'. Disimpan di sesi pengguna."""
from .triangulasi import mode_tersedia

LABEL_MODE = {"publik": "Publik asli", "sintetis": "Sintetis", "gabungan": "Gabungan"}


def pilihan_mode(request):
    if not hasattr(request, "_mode_tersedia"):
        request._mode_tersedia = mode_tersedia() or ["publik"]
    return request._mode_tersedia


def mode_aktif(request):
    """Default: Publik asli bila ada data publik; selain itu mode pertama yang tersedia."""
    tersedia = pilihan_mode(request)
    m = request.session.get("mode_data") if hasattr(request, "session") else None
    return m if m in tersedia else tersedia[0]


def filter_mode(qs, mode):
    if mode == "publik":
        return qs.filter(is_sintetis=False)
    if mode == "sintetis":
        return qs.filter(is_sintetis=True)
    return qs
