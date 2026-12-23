from django.core.management.base import BaseCommand

from surveilans.audit import catat
from surveilans.triangulasi import hitung_ulang_semua


class Command(BaseCommand):
    help = "Hitung ulang skor triangulasi seluruh sel (jalankan mingguan via cron/Celery beat)."

    def handle(self, *args, **opts):
        n = hitung_ulang_semua()
        catat(None, "hitung_skor", "management command", {"sel": n})
        self.stdout.write(self.style.SUCCESS(f"{n} sel triangulasi dihitung ulang."))
