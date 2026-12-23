"""Backtest prakiraan eksperimental dengan asal bergulir (protokol: surveilans/prakiraan/metode.py).

Bawaan hanya menampilkan hasil (tidak menyimpan). Dengan --simpan, hasil uji disimpan dan prakiraan dibuat HANYA untuk model yang
lolos syarat protokol. Prakiraan tidak ikut skor dan tidak memicu notifikasi.
"""
from django.core.management.base import BaseCommand

from surveilans.prakiraan import data, metode


class Command(BaseCommand):
    help = "Uji prakiraan eksperimental (backtest asal bergulir) dan, bila lolos, simpan prakiraan."

    def add_arguments(self, p):
        p.add_argument("--sasaran", choices=[s["kode"] for s in metode.SASARAN], help="Hanya satu sasaran")
        p.add_argument("--simpan", action="store_true", help="Simpan hasil uji dan prakiraan model yang lolos")

    def handle(self, *a, **o):
        n, lolos = data.jalankan(o["sasaran"], o["simpan"], cetak=self.stdout.write)
        self.stdout.write(f"{n} model-sasaran diuji, {lolos} lolos syarat protokol {metode.VERSI_PROTOKOL}."
                          + ("" if o["simpan"] else " (tidak disimpan; tambahkan --simpan)"))
