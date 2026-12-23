import hashlib
import re

from django.conf import settings
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError

from surveilans import dukungan as D
from surveilans.audit import catat
from surveilans.models import AuditLog

AKSI = "ringkasan_terkirim"


def parse_minggu(teks):
    m = re.fullmatch(r"(\d{4})-?W?(\d{1,2})", teks or "")
    if not m:
        raise CommandError("--minggu harus berbentuk YYYY-WW, mis. 2026-42")
    return int(m.group(1)), int(m.group(2))


def kunci_kirim(mode, tahun, minggu, penerima, provinsi=""):
    """Kunci pencegah kirim ganda: mode/minggu/provinsi/hash penerima (alamat tidak disimpan di log)."""
    h = hashlib.sha256(",".join(sorted(penerima)).encode()).hexdigest()[:12]
    return f"{mode}/{tahun}-W{minggu:02d}/{provinsi or 'semua'}/{h}"


def rencana(r, penerima_semua, per_provinsi):
    """Ringkasan -> [(provinsi_kode|'', judul_provinsi, penerima, ringkasan_terfilter)].

    Bila ada daftar penerima per provinsi, tiap provinsi dengan daftar sendiri mendapat email sendiri berisi sinyal provinsinya;
    sinyal provinsi tanpa daftar sendiri (atau semuanya, bila tidak ada pemetaan) dikirim ke penerima umum."""
    if not per_provinsi:
        return [("", "semua provinsi", list(penerima_semua), r)] if penerima_semua else []
    kodes = {s["provinsi_kode"]: nama for nama, d in r["provinsi"].items() for s in d}
    rencana_ = []
    sisa = {}
    for nama, daftar in r["provinsi"].items():
        for s in daftar:
            kode = s["provinsi_kode"]
            if per_provinsi.get(kode):
                sisa.setdefault(("p", kode), {}).setdefault(nama, []).append(s)
            else:
                sisa.setdefault(("umum", ""), {}).setdefault(nama, []).append(s)
    for (jenis, kode), prov in sisa.items():
        sub = {**r, "provinsi": prov}
        if jenis == "p":
            rencana_.append((kode, kodes.get(kode, kode), list(per_provinsi[kode]), sub))
        elif penerima_semua:
            rencana_.append(("", "provinsi tanpa daftar sendiri", list(penerima_semua), sub))
    return rencana_


class Command(BaseCommand):
    help = ("Ringkasan mingguan sinyal skor >= 2 lewat email (agregat, tanpa data individu). Bawaan: HANYA tampilkan (dry-run). "
            "Gunakan --kirim untuk mengirim; pengiriman ganda untuk minggu/penerima yang sama dicegah kecuali --paksa. "
            "Pengaturan: RINGKASAN_PENERIMA, RINGKASAN_PENERIMA_PROVINSI, DASHBOARD_URL, EMAIL_*.")

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["publik", "sintetis", "gabungan"], default="publik")
        parser.add_argument("--minggu", help="YYYY-WW (bawaan: minggu terbaru yang punya data manusia).")
        parser.add_argument("--kirim", action="store_true", help="Kirim sungguhan (tanpa ini hanya menampilkan isi).")
        parser.add_argument("--paksa", action="store_true", help="Kirim ulang walau sudah pernah terkirim.")
        parser.add_argument("--penerima", nargs="*", help="Timpa daftar penerima (mengabaikan pemetaan per provinsi).")

    def handle(self, *args, **o):
        mode = o["mode"]
        if o["minggu"]:
            tahun, minggu = parse_minggu(o["minggu"])
        else:
            akhir = D.minggu_data_terakhir(mode)
            if not akhir:
                raise CommandError(f"Tidak ada data untuk mode {mode}.")
            tahun, minggu = akhir
        r = D.ringkasan_mingguan(mode, tahun, minggu)
        penerima = o["penerima"] if o["penerima"] is not None else list(settings.RINGKASAN_PENERIMA)
        per_prov = {} if o["penerima"] is not None else {k: v for k, v in settings.RINGKASAN_PENERIMA_PROVINSI.items() if v}
        n_sinyal = sum(len(v) for v in r["provinsi"].values())
        self.stdout.write(self.style.MIGRATE_HEADING(
            f"Ringkasan {r['minggu']} (mode {mode}): {n_sinyal} sinyal skor >= 2 dari {len(r['provinsi'])} provinsi"))
        paket = rencana(r, penerima, per_prov)
        if not paket:
            self.stdout.write(self.style.WARNING(
                "Tidak ada penerima: set RINGKASAN_PENERIMA (atau RINGKASAN_PENERIMA_PROVINSI) atau pakai --penerima. "
                "Isi ringkasan untuk semua provinsi:\n"))
            self.stdout.write(D.susun_teks(r, settings.DASHBOARD_URL))
            return
        if n_sinyal == 0:
            self.stdout.write("Tidak ada sinyal skor >= 2 pada minggu ini: tidak ada email yang dikirim.")
            return
        terkirim = lewat = 0
        for kode, judul, to, sub in paket:
            teks = D.susun_teks(sub, settings.DASHBOARD_URL)
            subjek = f"[SINYAL] {r['minggu']}: {sum(len(v) for v in sub['provinsi'].values())} sinyal ({judul})"
            kunci = kunci_kirim(mode, tahun, minggu, to, kode)
            if not o["kirim"]:
                self.stdout.write(f"--- DRY-RUN: ke {len(to)} penerima | {subjek}\n{teks}\n")
                continue
            if not o["paksa"] and AuditLog.objects.filter(aksi=AKSI, objek=kunci).exists():
                self.stdout.write(f"Dilewati (sudah terkirim): {judul}")
                lewat += 1
                continue
            EmailMessage(subjek, teks, settings.DEFAULT_FROM_EMAIL, to).send(fail_silently=False)
            catat(None, AKSI, kunci, {"penerima": len(to), "sinyal": sum(len(v) for v in sub['provinsi'].values()),
                                      "peringatan_data": len(r["kualitas"]["pesan"])})
            terkirim += 1
            self.stdout.write(self.style.SUCCESS(f"Terkirim: {judul} ({len(to)} penerima)"))
        if o["kirim"]:
            self.stdout.write(f"Selesai: {terkirim} terkirim, {lewat} dilewati.")
        else:
            self.stdout.write("Ini DRY-RUN. Tambahkan --kirim untuk mengirim.")
