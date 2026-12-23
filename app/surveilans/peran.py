"""Peran pengguna berbasis Django Groups."""
from functools import wraps

from django.core.exceptions import PermissionDenied

# Peran lazim: Admin (akun superuser), Analis, Petugas input, Pembaca. Nama konstanta Python dipertahankan; nilainya adalah nama grup di basis data.
# Admin = superuser (tidak memerlukan grup). Koordinator sektor = Pembaca yang ditugaskan ke satu sektor dan cakupan wilayah (ProfilKoordinasi).
ADMIN_ANALIS = "Analis"
VIEWER = "Pembaca"
INPUT_DATA = "Petugas input"
SEMUA_PERAN = [ADMIN_ANALIS, VIEWER, INPUT_DATA]


def punya_peran(user, *peran):
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    return user.groups.filter(name__in=peran).exists()


# Izin halus per tindakan. Peran (grup) hanyalah PAKET BAWAAN izin; izin juga dapat diberikan per pengguna atau per grup lewat
# Django (izin "surveilans.izin_<kode>"), tanpa mengubah peran. Superuser (Admin) memiliki semua izin.
IZIN = {
    "unggah": "Mengunggah data (CSV dan format bebas) dan melihat laporan validasinya",
    "impor": "Mengimpor unggahan yang sudah divalidasi ke basis data",
    "ubah_status_sinyal": "Mengubah status sinyal",
    "tarik_kembali_unggahan": "Menarik kembali unggahan yang sudah diimpor",
    "tarik_data_publik": "Menjalankan penarikan data publik dan konektor",
    "lihat_audit": "Melihat log audit",
    "unduh_berkas_asli": "Mengunduh berkas asli unggahan format bebas",
    "kelola_akses": "Melihat ikhtisar hak akses semua pengguna",
    "catat_tinjauan": "Mencatat keputusan dan catatan Tinjauan temuan",
}
PAKET_PERAN = {
    ADMIN_ANALIS: set(IZIN) - {"kelola_akses"},
    INPUT_DATA: {"unggah", "impor"},
    VIEWER: set(),
}


def izin_efektif(user):
    """Himpunan izin yang berlaku: paket peran + izin Django per pengguna atau grup. Superuser: semuanya."""
    if not user.is_authenticated:
        return set()
    if user.is_superuser:
        return set(IZIN)
    hasil = set()
    for g in user.groups.values_list("name", flat=True):
        hasil |= PAKET_PERAN.get(g, set())
    hasil |= {k for k in IZIN if user.has_perm(f"surveilans.izin_{k}")}
    return hasil


def punya_izin(user, kode):
    return kode in izin_efektif(user)


def wajib_izin(kode):
    def dekorator(view):
        @wraps(view)
        def bungkus(request, *a, **kw):
            if not punya_izin(request.user, kode):
                raise PermissionDenied("Anda tidak memiliki izin untuk tindakan ini.")
            return view(request, *a, **kw)
        return bungkus
    return dekorator


def bisa_unggah(user):
    return punya_izin(user, "unggah")


def bisa_analisis(user):
    return punya_peran(user, ADMIN_ANALIS)


def wajib_peran(*peran):
    def dekorator(view):
        @wraps(view)
        def bungkus(request, *a, **kw):
            if not punya_peran(request.user, *peran):
                raise PermissionDenied("Peran Anda tidak memiliki akses ke halaman ini.")
            return view(request, *a, **kw)
        return bungkus
    return dekorator
