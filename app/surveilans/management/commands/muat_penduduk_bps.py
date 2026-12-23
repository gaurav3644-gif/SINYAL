"""Muat penduduk per kab/kota dari tabel BPS (Excel/CSV unduhan). Bawaan: PERIKSA saja; --simpan untuk menyimpan.

Contoh:
    python manage.py muat_penduduk_bps tabel_bps.xlsx --tahun 2020            # periksa (tidak menyimpan)
    python manage.py muat_penduduk_bps tabel_bps.xlsx --tahun 2020 --simpan   # simpan setelah laporan terlihat benar
Pilihan lain: --lembar NAMA, --kolom-jumlah "Jumlah", --satuan 1000 (bila tabel dalam ribu jiwa),
              --alias "Nama di berkas=3273" (boleh berulang), --sebagian (izinkan cakupan di bawah 90%).
"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from surveilans.audit import catat
from surveilans.models import AliasWilayah, PendudukWilayah, SumberData, Wilayah
from surveilans.penduduk_bps import baca_dan_ekstrak
from surveilans.format_bebas.wilayah import norm_alias
from surveilans.sumber import pastikan_sumber

SUMBER_KODE = "bps_penduduk"
RENTANG_NASIONAL = (200_000_000, 330_000_000)
CAKUPAN_MIN = 0.9


class Command(BaseCommand):
    help = "Muat penduduk per kab/kota dari tabel BPS (Excel/CSV). Tanpa --simpan hanya memeriksa."

    def add_arguments(self, p):
        p.add_argument("berkas", help="Berkas .xlsx, .xls, atau .csv hasil unduhan dari situs BPS")
        p.add_argument("--tahun", type=int, required=True, help="Tahun data pada tabel (mis. 2020)")
        p.add_argument("--lembar", default=None, help="Nama lembar Excel (bawaan: dipilih otomatis)")
        p.add_argument("--kolom-jumlah", default=None, help="Potongan judul kolom jumlah atau nomor kolom (mulai 0)")
        p.add_argument("--satuan", type=int, default=1, help="Pengali angka (1000 bila tabel dalam ribu jiwa)")
        p.add_argument("--alias", action="append", default=[], help='"Nama di berkas=KODE4" untuk nama yang tidak cocok')
        p.add_argument("--simpan", action="store_true", help="Simpan ke basis data (bawaan: hanya periksa)")
        p.add_argument("--sebagian", action="store_true", help="Izinkan menyimpan walau cakupan kab/kota di bawah 90%%")

    def handle(self, *a, **o):
        path = Path(o["berkas"])
        if not path.exists():
            raise CommandError(f"Berkas tidak ditemukan: {path}")
        alias = {norm_alias(x.alias): x.kode for x in AliasWilayah.objects.all()}
        for s in o["alias"]:
            if "=" not in s:
                raise CommandError('Format --alias: "Nama di berkas=KODE4"')
            n, _, k = s.partition("=")
            if k.strip() not in {w.kode for w in Wilayah.objects.all()}:
                raise CommandError(f"Kode wilayah tidak dikenal pada --alias: {k}")
            alias[norm_alias(n)] = k.strip()
        lap = baca_dan_ekstrak(path.name, path.read_bytes(), alias=alias, lembar=o["lembar"],
                               kolom_jumlah=o["kolom_jumlah"], tahun=o["tahun"], satuan=o["satuan"])
        n_ref = Wilayah.objects.count()
        cakupan = len(lap["cocok"]) / n_ref if n_ref else 0
        w = self.stdout.write
        w(f"Lembar dipakai : {lap['lembar']}  (tersedia: {', '.join(lap['lembar_tersedia'])})")
        w(f"Kolom nama     : {lap['kolom_nama']}   Kolom jumlah: {lap['kolom_jumlah']}  judul: \"{lap['judul_jumlah']}\"")
        w(f"Cocok          : {len(lap['cocok'])} dari {n_ref} kab/kota ({cakupan:.0%})")
        w(f"Total penduduk : {lap['total']:,}")
        w(f"Dilewati       : {lap['dilewati']} baris (provinsi, total, kosong)")
        if lap["ganda"]:
            w(self.style.WARNING(f"Ganda ({len(lap['ganda'])}): kode yang sama muncul lebih dari sekali; nilai pertama dipakai"))
            for g in lap["ganda"][:10]:
                w(f"    {g['nama']} -> {g['kode']}  ({g['jumlah']:,} vs {g['pertama']:,})")
        if lap["belum_cocok"]:
            w(self.style.WARNING(f"BELUM COCOK ({len(lap['belum_cocok'])}): periksa, lalu beri --alias \"Nama=KODE\""))
            for b in lap["belum_cocok"][:40]:
                w(f"    {b['nama']}  [{b['provinsi'] or '-'}]  {b['jumlah']:,}  saran: {'; '.join(b['saran']) or '-'}")
        sudah = set(PendudukWilayah.objects.filter(sumber__pk=SUMBER_KODE, tahun=o["tahun"]).values_list("wilayah_id", flat=True))
        if sudah:
            w(f"Catatan        : sudah ada {len(sudah)} baris BPS tahun {o['tahun']}; --simpan akan menggantinya")
        if not o["simpan"]:
            w(self.style.SUCCESS("PERIKSA SAJA: tidak ada yang disimpan. Tambahkan --simpan bila laporan di atas sudah benar."))
            return
        if not lap["cocok"]:
            raise CommandError("Tidak ada wilayah yang cocok; tidak disimpan.")
        if cakupan < CAKUPAN_MIN and not o["sebagian"]:
            raise CommandError(f"Cakupan {cakupan:.0%} < 90%. Periksa daftar BELUM COCOK, atau gunakan --sebagian bila tabel memang parsial.")
        if cakupan >= CAKUPAN_MIN and not RENTANG_NASIONAL[0] <= lap["total"] <= RENTANG_NASIONAL[1]:
            raise CommandError(f"Total {lap['total']:,} di luar rentang wajar nasional (200-330 juta). "
                               "Periksa kolom jumlah dan --satuan (1000 bila tabel dalam ribu jiwa).")
        pastikan_sumber()
        sumber = SumberData.objects.get(pk=SUMBER_KODE)
        PendudukWilayah.objects.filter(sumber=sumber, tahun=o["tahun"]).delete()
        PendudukWilayah.objects.bulk_create([PendudukWilayah(wilayah_id=b["kode"], tahun=o["tahun"], jumlah=b["jumlah"], sumber=sumber)
                                             for b in lap["cocok"]])
        catat(None, "muat_penduduk_bps", path.name, {"tahun": o["tahun"], "wilayah": len(lap["cocok"]), "total": lap["total"],
                                                      "belum_cocok": len(lap["belum_cocok"])})
        w(self.style.SUCCESS(f"Tersimpan: {len(lap['cocok'])} kab/kota, tahun {o['tahun']}, sumber BPS."))
