from .models import AuditLog


def ip_klien(request):
    if request is None:
        return None
    # Di belakang Nginx, set X-Forwarded-For hanya dari proxy tepercaya.
    return request.META.get("REMOTE_ADDR")


def catat(request, aksi, objek="", detail=None, pengguna=None):
    AuditLog.objects.create(
        pengguna=pengguna or (request.user if request is not None and request.user.is_authenticated else None),
        aksi=aksi, objek=str(objek)[:200], detail=detail or {}, alamat_ip=ip_klien(request),
    )
