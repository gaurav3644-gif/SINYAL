"""Perintah KANONIK untuk menarik data publik asli. Alias kompatibel: `ambil_data_publik` (sintaks versi laptop)."""
import re
import time

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from surveilans.konektor import KONEKTOR
from surveilans.models import TarikanData
from surveilans.sumber import pastikan_sumber
from surveilans.triangulasi import hitung_ulang_semua

URUTAN = ["who_fluid", "who_flunet", "sentinel_pkm", "sentinel_rs", "pkh_sitrep", "nasa_power", "chirps", "skdr_pdf", "openaq_pm25",
          "open_meteo_era5", "open_meteo_cams", "worldpop", "firms", "dhis2"]


def parse_minggu(teks):
    """'2025-01', '2025-W01' -> (2025, 1)."""
    m = re.fullmatch(r"(\d{4})-?W?(\d{1,2})", teks or "")
    if not m:
        raise CommandError("--sejak harus berbentuk YYYY-WW, mis. 2025-01 (atau tanggal YYYY-MM-DD pada ambil_data_publik)")
    return int(m.group(1)), int(m.group(2))


def cek_peran_db(izinkan_campur=False):
    if settings.DB_PERAN == "sintetis" and not izinkan_campur:
        raise CommandError(
            f"Basis data ini khusus DATA CONTOH/SINTETIS ({settings.DATABASES['default']['NAME']}). Data publik asli "
            "disimpan di DATA_NYATA_publik.sqlite3 (pakai JALANKAN_DASHBOARD.bat / PERBARUI_DATA.bat, atau set "
            "SQLITE_PATH). Tambahkan --izinkan-campur bila memang ingin mencampur.")


def jalankan_konektor(daftar, sejak_per=None, offline=False, pemicu="perintah", pengguna=None, opsi=None,
                      tarikan=None, stdout=None, style=None):
    """Jalankan konektor berurutan. sejak_per: {kode: (tahun, minggu)|None}. Kembalikan {kode: TarikanData}."""
    pastikan_sumber()
    from surveilans.konektor.dasar import bersihkan_tarikan_basi
    n_basi = bersihkan_tarikan_basi()
    if n_basi and stdout:
        stdout.write(f"{n_basi} tarikan lama yang terhenti ditandai gagal (dapat dilanjutkan; arsip dipakai ulang).")
    siap = {t.konektor: t for t in TarikanData.objects.filter(pk__in=tarikan or [], status="berjalan")}
    hasil = {}
    for kode in [k for k in URUTAN if k in daftar]:
        t0 = time.time()
        if stdout:
            stdout.write(f"[{kode}] mulai ...")
        k = KONEKTOR[kode](offline=offline, sejak=(sejak_per or {}).get(kode), pemicu=pemicu, pengguna=pengguna,
                           opsi=dict(opsi or {}))
        t = k.jalankan(tarikan=siap.get(kode))
        hasil[kode] = t
        if stdout:
            stdout.write(f"[{kode}] {t.status}: {t.baris} baris, data {t.data_awal or '-'} s.d. {t.data_akhir or '-'}, "
                         f"unduh {t.unduhan}, cache {t.dari_cache}, {len(t.galat)} pesan, {time.time() - t0:.0f} dtk")
            for g in t.galat[:5]:
                stdout.write(f"    ! {g}")
    return hasil


class Command(BaseCommand):
    help = ("Tarik data PUBLIK asli (WHO FluID/FluNet, Sitrep PKH, CHIRPS v3, NASA POWER, SKDR PDF), simpan arsip asli "
            "ber-SHA-256, lalu hitung ulang skor. Kegagalan satu konektor tidak menghentikan yang lain. "
            "Alias: ambil_data_publik.")

    def add_arguments(self, parser):
        parser.add_argument("--sumber", nargs="*", default=None,
                            help=f"Konektor yang dijalankan (default semua): {', '.join(URUTAN)}")
        parser.add_argument("--sejak", default=None, help="Mulai dari minggu ISO YYYY-WW (default: bawaan konektor)")
        parser.add_argument("--offline", action="store_true", help="Pakai arsip tersimpan saja (tanpa jaringan)")
        parser.add_argument("--paksa", action="store_true", help="Unduh ulang walau arsip sudah ada (PKH, CHIRPS)")
        parser.add_argument("--tanpa-hitung", action="store_true", help="Jangan hitung ulang skor setelah tarik")
        parser.add_argument("--pemicu", default="perintah", help="Label pemicu (perintah/jadwal/pengguna:<nama>)")
        parser.add_argument("--pengguna", default=None, help="Username pemicu (untuk audit)")
        parser.add_argument("--izinkan-campur", action="store_true",
                            help="Izinkan menarik data publik ke basis data DATA CONTOH/SINTETIS")
        parser.add_argument("--tarikan", nargs="*", type=int, default=None,
                            help="(internal) id TarikanData berstatus 'berjalan' yang dibuat halaman web")

    def handle(self, *args, **o):
        sejak = parse_minggu(o["sejak"]) if o["sejak"] else None
        daftar = o["sumber"] or [k for k in URUTAN if k != "dhis2" or (settings.DHIS2_URL and settings.DHIS2_TOKEN)]
        salah = [s for s in daftar if s not in KONEKTOR]
        if salah:
            raise CommandError(f"Konektor tidak dikenal: {salah}. Pilihan: {', '.join(URUTAN)}")
        cek_peran_db(o["izinkan_campur"])
        pengguna = get_user_model().objects.filter(username=o["pengguna"]).first() if o["pengguna"] else None
        jalankan_konektor(daftar, {k: sejak for k in daftar}, offline=o["offline"], pemicu=o["pemicu"],
                          pengguna=pengguna, opsi={"paksa": o["paksa"]}, tarikan=o["tarikan"], stdout=self.stdout)
        if not o["tanpa_hitung"]:
            t0 = time.time()
            n = hitung_ulang_semua()
            self.stdout.write(self.style.SUCCESS(f"Skor dihitung ulang: {n} sel ({time.time() - t0:.0f} dtk)."))
            try:   # prakiraan eksperimental nasional ikut disegarkan agar tidak basi terhadap data terbaru; kegagalan tidak boleh mengganggu penarikan
                from surveilans.prakiraan import data as prakiraan_data
                for s in ("nasional_ili", "nasional_sari"):
                    prakiraan_data.jalankan(s, simpan=True, cetak=lambda *_: None)
                self.stdout.write("Uji dan prakiraan nasional disegarkan.")
            except Exception as e:  # noqa: BLE001
                self.stdout.write(self.style.WARNING(f"Prakiraan tidak disegarkan: {e}"))
