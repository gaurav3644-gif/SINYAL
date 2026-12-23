from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand

from surveilans.peran import ADMIN_ANALIS, INPUT_DATA, VIEWER

# HANYA UNTUK DEMO LOKAL. Jangan dipakai di server yang dapat diakses publik.
DEMO = [
    ("admin", "admin", ADMIN_ANALIS, True),
    ("analis", "analis", ADMIN_ANALIS, False),
    ("viewer", "viewer", VIEWER, False),
    ("petugas", "petugas", INPUT_DATA, False),
]


class Command(BaseCommand):
    help = "Buat akun demo (admin, analis, viewer, petugas). Hanya untuk demo lokal."

    def handle(self, *args, **opts):
        for username, pw, grup, su in DEMO:
            u, _ = User.objects.get_or_create(username=username)
            u.set_password(pw)
            u.is_superuser = u.is_staff = su
            u.save()
            u.groups.set([Group.objects.get_or_create(name=grup)[0]])
            self.stdout.write(f"  {username:8s} / {pw:18s} -> {grup}{' (superuser)' if su else ''}")
        self.stdout.write(self.style.WARNING("Akun demo dibuat. Ganti/hapus sebelum dipakai di luar demo lokal."))
