"""ALIAS kompatibel (versi laptop / .bat) untuk perintah kanonik `tarik_data_publik`.

Sintaks lama tetap berlaku:
    python manage.py ambil_data_publik                       # semua: who pkh nasa_power chirps skdr
    python manage.py ambil_data_publik who pkh               # subset
    python manage.py ambil_data_publik nasa_power chirps --sejak 2023-01-01
    python manage.py ambil_data_publik --minggu 12 --paksa --tanpa-skor --hapus-sintetis
Pemetaan nama: who -> who_fluid + who_flunet, pkh -> pkh_sitrep, skdr -> skdr_pdf.
--minggu N / --sejak TANGGAL membatasi periode konektor lingkungan, PKH, dan SKDR (WHO selalu riwayat penuh,
satu berkas kecil). Bila tidak ada data sama sekali untuk konektor itu, riwayat bawaan konektor dipakai
(NASA POWER sejak 2020, CHIRPS sejak 2024, PKH sejak Mei 2025, SKDR sejak 2025) supaya baseline terbentuk.
"""
import time
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from surveilans.audit import catat
from surveilans.models import DataHewan, DataLingkungan, DataManusia, KejadianHewanBulanan, PeriodeLaporan, SeriKonteks
from surveilans.triangulasi import hitung_ulang_semua

from .tarik_data_publik import cek_peran_db, jalankan_konektor

PETA = {"who": ["who_fluid", "who_flunet"], "sentinel": ["sentinel_pkm", "sentinel_rs"], "pkh": ["pkh_sitrep"],
        "nasa_power": ["nasa_power"], "chirps": ["chirps"], "skdr": ["skdr_pdf"], "openaq": ["openaq_pm25"],
        "open_meteo": ["open_meteo_era5", "open_meteo_cams"], "penduduk": ["worldpop"], "titik_panas": ["firms"],
        "dhis2": ["dhis2"]}
PILIHAN = list(PETA)


def ada_data(kode):
    from surveilans.konektor.chirps import kode_sumber
    if kode in ("who_fluid", "who_flunet", "skdr_pdf"):
        return SeriKonteks.objects.filter(sumber_id=kode, is_sintetis=False).exists()
    if kode in ("openaq_pm25", "open_meteo_cams"):
        from surveilans.models import UdaraMingguan
        return UdaraMingguan.objects.filter(stasiun__sumber_id=kode).exists()
    if kode in ("sentinel_pkm", "sentinel_rs"):
        return DataManusia.objects.filter(sumber_id=kode, is_sintetis=False).exists()
    if kode == "pkh_sitrep":
        return KejadianHewanBulanan.objects.filter(is_sintetis=False).exists()
    if kode == "firms":
        from surveilans.models import TitikPanasMingguan
        return PeriodeLaporan.objects.filter(sumber_id="firms_viirs").exists()
    if kode == "worldpop":
        from surveilans.models import PendudukWilayah
        return PendudukWilayah.objects.exists()
    sumber = kode_sumber() if kode == "chirps" else kode
    return DataLingkungan.objects.filter(sumber_id=sumber, is_sintetis=False).exists()


class Command(BaseCommand):
    help = "Alias `tarik_data_publik` dengan sintaks lama: ambil_data_publik [who pkh nasa_power chirps skdr] [opsi]."

    def add_arguments(self, parser):
        # tanpa `choices`: argparse (3.12–3.14) menolak default [] untuk nargs="*" + choices -> dicek manual
        parser.add_argument("sumber", nargs="*", default=[], metavar="SUMBER",
                            help=f"Subset konektor ({', '.join(PILIHAN)}); kosong = semua.")
        parser.add_argument("--minggu", type=int, default=12,
                            help="Jumlah minggu terakhir yang diambil ulang bila data sudah ada (bawaan 12).")
        parser.add_argument("--sejak", help="Mulai dari tanggal YYYY-MM-DD (mis. 2023-01-01 untuk baseline).")
        parser.add_argument("--paksa", action="store_true", help="Ambil ulang walau arsip sudah ada.")
        parser.add_argument("--tanpa-skor", action="store_true", help="Jangan hitung ulang skor di akhir.")
        parser.add_argument("--hapus-sintetis", action="store_true",
                            help="Hapus baris DATA CONTOH di lapisan yang berhasil diisi data nyata oleh run ini.")
        parser.add_argument("--izinkan-campur", action="store_true",
                            help="Izinkan menarik data publik ke basis data DATA CONTOH/SINTETIS.")
        parser.add_argument("--pemicu", default="perintah")

    def handle(self, *args, **o):
        cek_peran_db(o["izinkan_campur"])
        salah = [x for x in o["sumber"] if x not in PETA]
        if salah:
            raise CommandError(f"Sumber tidak dikenal: {', '.join(salah)}. Pilihan: {', '.join(PILIHAN)}")
        pilih = o["sumber"] or PILIHAN
        daftar = [k for p in pilih for k in PETA[p]]
        if o["sejak"]:
            try:
                d = date.fromisoformat(o["sejak"])
            except ValueError as e:
                raise CommandError("--sejak harus tanggal YYYY-MM-DD, mis. 2023-01-01") from e
            batas = d.isocalendar()[:2]
            sejak_per = {k: tuple(batas) for k in daftar if not k.startswith("who_")}
        else:
            batas = (date.today() - timedelta(weeks=o["minggu"])).isocalendar()[:2]
            # konektor yang belum punya data memakai riwayat bawaannya (baseline)
            sejak_per = {k: tuple(batas) for k in daftar if not k.startswith("who_") and ada_data(k)}
        hasil = jalankan_konektor(daftar, sejak_per, pemicu=o["pemicu"], opsi={"paksa": o["paksa"]},
                                  stdout=self.stdout)
        gagal = [k for k, t in hasil.items() if t.status == "gagal"]
        berhasil = {k for k, t in hasil.items() if t.status != "gagal"}

        dihapus = {}
        if o["hapus_sintetis"]:
            if "pkh_sitrep" in berhasil:
                dihapus["hewan"] = DataHewan.objects.filter(is_sintetis=True).delete()[0]
            if berhasil & {"nasa_power", "chirps"}:
                dihapus["lingkungan"] = DataLingkungan.objects.filter(is_sintetis=True).delete()[0]
            self.stdout.write(f"Baris DATA CONTOH dihapus: {dihapus or 'tidak ada'}")
        sisa = sum(m.objects.filter(is_sintetis=True).count() for m in (DataManusia, DataHewan, DataLingkungan))
        if sisa:
            self.stdout.write(self.style.WARNING(
                f"Basis data ini juga memuat {sisa} baris DATA CONTOH/sintetis. Skor dihitung terpisah per mode "
                "(Publik asli | Sintetis | Gabungan), tetapi untuk dashboard data nyata sebaiknya pakai "
                "DATA_NYATA_publik.sqlite3 atau --hapus-sintetis."))
        n = None
        if not o["tanpa_skor"]:
            t0 = time.time()
            n = hitung_ulang_semua()
            self.stdout.write(self.style.SUCCESS(f"Skor dihitung ulang untuk {n} sel ({time.time() - t0:.0f} dtk)."))
        catat(None, "konektor_publik", ",".join(pilih), {"gagal": gagal, "sel": n, "hapus_sintetis": dihapus,
                                                         "alias_dari": "ambil_data_publik"})
        if gagal:
            raise CommandError(f"Konektor gagal: {', '.join(gagal)} (konektor lain tetap tersimpan; lihat halaman Sumber publik)")
