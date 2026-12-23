from datetime import date, timedelta

from django.core.management.base import BaseCommand

from surveilans import prior as P
from surveilans import triangulasi as T
from surveilans.dukungan import minggu_data_terakhir

NAMA = {"jumlah_ili": "ILI", "jumlah_sari": "SARI"}
AMBANG_PERBAIKAN = 0.95      # prior dianggap lebih baik bila MAE-nya <= 95% MAE tanpa prior


def tahun_uji(s, n=3):
    """Tahun kalender lengkap terakhir (>= 45 minggu bernilai) yang punya riwayat sebelumnya, paling baru n tahun."""
    per = {}
    for o in s:
        per[date.fromordinal(o).isocalendar()[0]] = per.get(date.fromordinal(o).isocalendar()[0], 0) + 1
    ada = sorted(y for y, c in per.items() if c >= 45)
    return ada[-n:]


class Command(BaseCommand):
    help = ("Bandingkan baseline manusia DENGAN dan TANPA prior musiman nasional (WHO FluID): (1) uji luar-sampel pada seri nasional, "
            "(2) dampak ke aktivasi lapisan manusia pada data kab/kota di basis data ini. Tidak menulis apa pun; "
            "pengaturan PRIOR_MUSIMAN_NASIONAL tidak diubah.")

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["publik", "sintetis", "gabungan"], default="publik")
        parser.add_argument("--tahun-uji", type=int, default=3, help="Jumlah tahun kalender terakhir untuk uji luar-sampel.")
        parser.add_argument("--minggu", type=int, default=26, help="Jumlah minggu terakhir untuk dampak ke skor.")

    def handle(self, *args, **o):
        mode = o["mode"]
        self.stdout.write(self.style.MIGRATE_HEADING("1. Uji luar-sampel pada seri NASIONAL FluID (prior hanya dari tahun sebelumnya)"))
        menang = total = 0
        ada_data = False
        for ind, nama in NAMA.items():
            s = P.seri_nasional(ind, mode)
            if not s:
                self.stdout.write(f"  {nama}: tidak ada seri nasional FluID di basis data (jalankan: manage.py tarik_data_publik --sumber who_fluid)")
                continue
            ada_data = True
            for y in tahun_uji(s, o["tahun_uji"]):
                b = P.backtest(s, y)
                if not b:
                    self.stdout.write(f"  {nama} {y}: riwayat sebelum {y} belum cukup untuk prior (butuh >= {P._par('PRIOR_MIN_TAHUN', 3)} tahun)")
                    continue
                total += 1
                lebih = b["mae_prior"] <= AMBANG_PERBAIKAN * b["mae_naif"]
                menang += lebih
                k = "n/a" if b["korelasi"] is None else f"{b['korelasi']:+.2f}"
                self.stdout.write(f"  {nama} {y}: n={b['n']:>2}  MAE tanpa prior={b['mae_naif']:.3f}  MAE dengan prior={b['mae_prior']:.3f}  "
                                  f"korelasi prediksi-observasi={k}  -> {'prior lebih baik' if lebih else 'prior TIDAK lebih baik'}")
        if ada_data and total:
            if menang * 3 >= total * 2:
                v = f"Prior lebih baik pada {menang} dari {total} uji: layak dipertimbangkan (tetap tinjau dampak di bagian 2)."
                self.stdout.write(self.style.SUCCESS("Kesimpulan: " + v))
            else:
                v = (f"Prior hanya lebih baik pada {menang} dari {total} uji: TIDAK didukung data. Pertahankan PRIOR_MUSIMAN_NASIONAL=0.")
                self.stdout.write(self.style.WARNING("Kesimpulan: " + v))
        self.stdout.write("  (MAE = rata-rata |rasio observasi - rasio prediksi|; tanpa prior memprediksi rasio 1. Uji ini TIDAK memakai data lokal.)\n")

        self.stdout.write(self.style.MIGRATE_HEADING(f"2. Dampak ke lapisan manusia (mode {mode}, {o['minggu']} minggu terakhir)"))
        fn = P.bangun_prior(mode)
        akhir = minggu_data_terakhir(mode)
        if not fn:
            self.stdout.write("  Tidak ada seri nasional untuk dijadikan prior: tidak ada dampak yang bisa dihitung.")
            return
        if not akhir:
            self.stdout.write("  Tidak ada data manusia kab/kota.")
            return
        d = T._muat(mode)
        o_akhir = T.senin(*akhir)
        rentang = {o_akhir - 7 * k for k in range(o["minggu"])}
        nama_w = {}
        from surveilans.models import Wilayah
        nama_w = dict(Wilayah.objects.values_list("kode", "nama"))
        dinilai = cadangan = 0
        naik, turun = [], []
        for wil, per in d["manusia"].items():
            for (s_, ind, sint), seri in per.items():
                for ords in sorted(rentang):
                    a = T.sinyal_manusia(seri, ords)
                    if a is None:
                        continue
                    dinilai += 1
                    if not a["metode"].startswith("tren"):
                        continue
                    cadangan += 1
                    b = T.sinyal_manusia(seri, ords, fn.get(ind))
                    if b is None or b["aktif"] == a["aktif"]:
                        continue
                    t, m = T.minggu_dari_ordinal(ords)
                    baris = (nama_w.get(wil, wil), f"{t}-W{m:02d}", NAMA.get(ind, ind), a["nilai"], a["ambang"], b["ambang"], b["metode"])
                    (naik if b["aktif"] else turun).append(baris)
        self.stdout.write(f"  Titik seri-minggu dinilai: {dinilai}; memakai aturan cadangan (tren 4 minggu, tempat prior berlaku): {cadangan}")
        self.stdout.write(f"  Berubah menjadi AKTIF dengan prior: {len(naik)} | berubah menjadi TIDAK aktif dengan prior: {len(turun)}")
        for judul, daftar in (("menjadi aktif", naik), ("menjadi tidak aktif", turun)):
            for w, mg, ind, nilai, a_, b_, met in daftar[:5]:
                self.stdout.write(f"    {judul}: {w} {mg} {ind}={nilai} (ambang tanpa prior {a_}, dengan prior {b_}; {met})")
        if not cadangan:
            self.stdout.write("  Tidak ada titik yang memakai aturan cadangan (riwayat lokal sudah cukup): prior tidak berpengaruh.")
        self.stdout.write("\nPrior hanya mengubah aturan CADANGAN; baseline historis lokal (>= 2 tahun) tidak disentuh.")
