from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from surveilans.audit import catat
from surveilans.models import BerkasAsli


class Command(BaseCommand):
    help = "Hapus file asli unggahan format bebas yang lebih tua dari N hari (retensi). Metadata & hash tetap disimpan."

    def add_arguments(self, parser):
        parser.add_argument("--hari", type=int, default=90)

    def handle(self, *args, **opts):
        batas = timezone.now() - timedelta(days=opts["hari"])
        n = 0
        for b in BerkasAsli.objects.filter(waktu__lt=batas).exclude(berkas=""):
            b.berkas.delete(save=False)
            b.berkas = ""
            b.save(update_fields=["berkas"])
            n += 1
        catat(None, "retensi_berkas_asli", f"> {opts['hari']} hari", {"dihapus": n})
        self.stdout.write(self.style.SUCCESS(f"{n} file asli dihapus."))
