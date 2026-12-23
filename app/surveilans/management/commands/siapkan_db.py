"""Siapkan basis data pada start pertama (idempoten; aman dijalankan setiap start).

  python manage.py siapkan_db              # peran dari settings.DB_PERAN (nama file SQLite)
  python manage.py siapkan_db --tanpa-tarik

- Wilayah: bila master < 514 kab/kota -> muat_wilayah (data/wilayah_nasional.geojson).
- Akun demo: bila belum ada pengguna -> buat_pengguna_demo.
- DB data NYATA: bila belum ada data publik -> tarik WHO + Sitrep PKH + NASA POWER (±10–20 menit, lalu hitung skor).
  Bila tarikan pertama terputus, jalankan lagi: bagian yang sudah tersimpan/terarsip dilewati.
- DB data CONTOH: bila belum ada data sintetis -> buat_data_contoh.
"""
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand

from surveilans.models import DataLingkungan, DataManusia, KejadianHewanBulanan, SeriKonteks, Wilayah

JUMLAH_WILAYAH = 514


class Command(BaseCommand):
    help = "Siapkan DB (wilayah 514, akun demo, data awal) bila masih kosong. Idempoten."

    def add_arguments(self, parser):
        parser.add_argument("--tanpa-tarik", action="store_true", help="Jangan tarik data publik/buat data contoh")

    def handle(self, *args, **o):
        peran = settings.DB_PERAN
        self.stdout.write(f"Basis data: {settings.DATABASES['default']['NAME']} (peran: {peran})")
        n = Wilayah.objects.count()
        if n < JUMLAH_WILAYAH:
            self.stdout.write(f"Memuat master wilayah nasional ({n} -> {JUMLAH_WILAYAH} kab/kota)...")
            call_command("muat_wilayah", verbosity=0)
            self.stdout.write(f"  {Wilayah.objects.count()} kab/kota dimuat.")
        if not get_user_model().objects.exists():
            call_command("buat_pengguna_demo")
        if o["tanpa_tarik"]:
            return
        if peran == "sintetis":
            if not DataManusia.objects.filter(is_sintetis=True).exists():
                self.stdout.write("Membuat DATA CONTOH/SINTETIS (±1–2 menit)...")
                call_command("buat_data_contoh", reset=True)
            return
        ada_publik = SeriKonteks.objects.filter(is_sintetis=False).exists() and \
            KejadianHewanBulanan.objects.filter(is_sintetis=False).exists() and \
            DataLingkungan.objects.filter(sumber_id="nasa_power", is_sintetis=False).exists()
        if not ada_publik:
            t0 = time.time()
            self.stdout.write("Mengambil data publik pertama kali: WHO (nasional), sentinel ILI/SARI (lapisan manusia), Sitrep PKH (514 kab/kota, 11 penyakit), "
                              "NASA POWER (suhu sejak 2020). Perkiraan 10–20 menit, tergantung internet...")
            try:
                call_command("ambil_data_publik", "who", "sentinel", "pkh", "nasa_power", stdout=self.stdout)
            except Exception as e:   # dashboard tetap dibuka; tarikan dapat diulang lewat PERBARUI_DATA.bat
                self.stderr.write(f"Sebagian tarikan gagal: {e}. Dashboard tetap dibuka; jalankan PERBARUI_DATA.bat nanti.")
            self.stdout.write(f"Selesai dalam {(time.time() - t0) / 60:.1f} menit. Curah hujan CHIRPS: jalankan "
                              "ISI_RIWAYAT_2023.bat (±40–75 menit, sekali saja).")
