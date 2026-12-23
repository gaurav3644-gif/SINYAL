from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand

from surveilans.models import ProfilKoordinasi, Wilayah
from surveilans.peran import VIEWER

# HANYA UNTUK DEMO/UJI koordinasi lintas sektor. Ganti atau hapus sebelum dipakai di server publik.
# (username, password, domain, cakupan): cakupan "" = semua kab/kota; "3201" = satu kab/kota; "32*" = semua kab/kota provinsi berkode 32.
# Nama pengguna = kata sandi (sengaja sederhana; aman hanya karena demo dijalankan di komputer sendiri, 127.0.0.1).
AKUN = [
    ("dinkes", "dinkes", "manusia", ""),
    ("peternakan", "peternakan", "hewan", ""),
    ("lingkungan", "lingkungan", "lingkungan", ""),
    ("dinkes_bogor", "dinkes_bogor", "manusia", "3201"),
    ("peternakan_bogor", "peternakan_bogor", "hewan", "3201"),
    # daerah pilot: Kab. Penajam Paser Utara (6409), Kota Pekanbaru (1471), Kota Mataram (5271), Kota Yogyakarta (3471)
    ("dinkes_ppu", "dinkes_ppu", "manusia", "6409"),
    ("peternakan_ppu", "peternakan_ppu", "hewan", "6409"),
    ("lingkungan_ppu", "lingkungan_ppu", "lingkungan", "6409"),
    ("dinkes_pekanbaru", "dinkes_pekanbaru", "manusia", "1471"),
    ("peternakan_pekanbaru", "peternakan_pekanbaru", "hewan", "1471"),
    ("lingkungan_pekanbaru", "lingkungan_pekanbaru", "lingkungan", "1471"),
    ("dinkes_mataram", "dinkes_mataram", "manusia", "5271"),
    ("peternakan_mataram", "peternakan_mataram", "hewan", "5271"),
    ("lingkungan_mataram", "lingkungan_mataram", "lingkungan", "5271"),
    ("dinkes_yogya", "dinkes_yogya", "manusia", "3471"),
    ("peternakan_yogya", "peternakan_yogya", "hewan", "3471"),
    ("lingkungan_yogya", "lingkungan_yogya", "lingkungan", "3471"),
]
# hierarki daerah: akun tingkat provinsi (cakupan "64*" = semua kab/kota di provinsi 64, termasuk yang ditambahkan kemudian)
for _prov, _kode in (("kaltim", "64*"), ("riau", "14*"), ("ntb", "52*"), ("diy", "34*")):
    for _awal, _dom in (("dinkes", "manusia"), ("peternakan", "hewan"), ("lingkungan", "lingkungan")):
        AKUN.append((f"{_awal}_prov_{_prov}", f"{_awal}_prov_{_prov}", _dom, _kode))


def wilayah_cakupan(kode):
    if not kode:
        return Wilayah.objects.none()
    return Wilayah.objects.filter(kode__startswith=kode[:-1]) if kode.endswith("*") else Wilayah.objects.filter(kode=kode)


class Command(BaseCommand):
    help = "Buat akun contoh per domain (manusia/hewan/lingkungan), sebagian dibatasi satu kab/kota."

    def handle(self, *args, **opts):
        grup, _ = Group.objects.get_or_create(name=VIEWER)
        for username, pw, domain, kode in AKUN:
            w = wilayah_cakupan(kode)
            if kode and not w.exists():   # cakupan kosong berarti SEMUA kab/kota: jangan buat akun yang cakupannya tak ada
                self.stdout.write(self.style.WARNING(f"  {username:22s} dilewati: kab/kota {kode} belum ada di master wilayah"))
                continue
            u, baru = User.objects.get_or_create(username=username)
            if baru:   # jangan menimpa password akun yang sudah ada
                u.set_password(pw)
                u.save()
            u.groups.add(grup)
            p, _ = ProfilKoordinasi.objects.update_or_create(pengguna=u, defaults={"domain": domain})
            if kode.endswith("*"):   # tingkat provinsi: simpan KODE provinsi (hierarki dinamis), bukan daftar kab/kota
                p.provinsi_kode = kode[:-1]
                p.save()
                p.wilayah.clear()
            else:
                if p.provinsi_kode:
                    p.provinsi_kode = ""
                    p.save()
                p.wilayah.set(w)
            cakupan = ("semua kab/kota" if not kode else f"{w.count()} kab/kota provinsi {kode[:-1]}" if kode.endswith("*")
                       else w.first().nama if w.exists() else f"kode {kode} tidak ada")
            self.stdout.write(f"  {username:18s} {pw if baru else '(sudah ada, password tetap)':22s} {domain:10s} {cakupan}")
