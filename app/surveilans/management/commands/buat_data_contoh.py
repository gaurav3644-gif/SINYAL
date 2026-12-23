from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from surveilans import sintetis
from surveilans.audit import catat
from surveilans.models import DataHewan, DataLingkungan, DataManusia, SelSkor, Sinyal, Unggahan
from surveilans.sumber import SUMBER, header_template
from surveilans.triangulasi import hitung_ulang_semua
from surveilans.validasi import buat_unggahan, impor_unggahan


class Command(BaseCommand):
    help = "Buat DATA CONTOH/SINTETIS (bukan data nyata), tulis CSV ke data/contoh/, impor lewat validasi, hitung skor."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Hapus dulu DATA CONTOH lama (baris is_sintetis, skor/sinyal mode sintetis & gabungan, "
                                 "unggahan sintetis). Data publik asli & unggahan asli TIDAK dihapus.")
        parser.add_argument("--izinkan-campur", action="store_true",
                            help="Izinkan data contoh di basis data DATA NYATA (tidak disarankan).")

    def handle(self, *args, **opts):
        from django.core.management.base import CommandError
        if settings.DB_PERAN == "nyata" and not opts.get("izinkan_campur"):
            raise CommandError(
                f"Basis data ini khusus DATA NYATA ({settings.DATABASES['default']['NAME']}); data contoh tidak "
                "dimasukkan agar tidak bercampur. Jalankan tanpa SQLITE_PATH (DATA_CONTOH_SINTETIS_demo.sqlite3) atau "
                "JALANKAN_DEMO_SINTETIS.bat. Tambahkan --izinkan-campur bila memang ingin mencampur.")
        call_command("muat_wilayah")
        if opts["reset"]:
            with transaction.atomic():
                for m in (DataManusia, DataHewan, DataLingkungan):
                    m.objects.filter(is_sintetis=True).delete()
                SelSkor.objects.filter(mode__in=["sintetis", "gabungan"]).delete()
                Sinyal.objects.filter(mode__in=["sintetis", "gabungan"]).delete()
                Unggahan.objects.filter(is_sintetis=True).delete()
        dir_contoh = settings.BASE_DIR / "data" / "contoh"
        dir_contoh.mkdir(parents=True, exist_ok=True)
        dir_tpl = settings.BASE_DIR / "templates_csv"
        dir_tpl.mkdir(exist_ok=True)
        for kode in SUMBER:
            (dir_tpl / f"template_{kode}.csv").write_text(",".join(header_template(kode)) + "\n", encoding="utf-8")

        akhir = sintetis.minggu_terakhir_lengkap()
        for kode, (nama, isi) in sintetis.generate(akhir).items():
            (dir_contoh / nama).write_text(isi, encoding="utf-8")
            u = buat_unggahan(kode, nama, isi.encode(), is_sintetis=True)
            h = impor_unggahan(u)
            self.stdout.write(f"  {nama}: lolos {u.jumlah_lolos}, peringatan {u.jumlah_peringatan}, "
                              f"ditolak {u.jumlah_ditolak} -> baru {h['baru']}, diperbarui {h['diperbarui']}")
        nama, isi = sintetis.contoh_bermasalah(akhir)
        (dir_contoh / nama).write_text(isi, encoding="utf-8")
        self.stdout.write(f"  Contoh file bermasalah untuk demo unggah: data/contoh/{nama}")
        for nama_b, isi_b in sintetis.contoh_berantakan(akhir).items():
            (dir_contoh / nama_b).write_bytes(isi_b)
            self.stdout.write(f"  Contoh file format bebas: data/contoh/{nama_b}")
        n = hitung_ulang_semua()   # mode yang punya data saja
        catat(None, "seed_data_contoh", "buat_data_contoh", {"sel": n, "minggu_akhir": f"{akhir[0]}-W{akhir[1]:02d}"})
        self.stdout.write(self.style.SUCCESS(f"Selesai. {n} sel dihitung; {SelSkor.objects.filter(skor__gte=2).count()} sel skor>=2."))
