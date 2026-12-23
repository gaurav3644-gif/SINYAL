from collections import defaultdict

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from surveilans import lag as L
from surveilans.models import DataHewan, DataLingkungan, DataManusia, UdaraMingguan
from surveilans.triangulasi import _filter_mode, senin

DRIVER = {"curah_hujan_mm": "curah hujan", "suhu_rata_c": "suhu rata-rata", "hewan": "kejadian hewan (mingguan)",
          "pm25": "PM2.5 (stasiun OpenAQ / model CAMS)"}
HASIL = {"ili": "jumlah_ili", "sari": "jumlah_sari"}
BATAS_LEMAH = 0.2


def seri_hasil(mode, indikator):
    """{(wilayah, sumber): {ordinal: nilai}} untuk satu indikator manusia."""
    out = defaultdict(dict)
    qs = _filter_mode(DataManusia.objects, mode).values("wilayah_id", "sumber_id", "tahun", "minggu", indikator)
    for r in qs:
        if r[indikator] is not None:
            out[(r["wilayah_id"], r["sumber_id"])][senin(r["tahun"], r["minggu"])] = r[indikator]
    return out


def seri_pendorong(mode, driver, sumber=None):
    """{wilayah: [{ordinal: nilai}, ...]} (satu seri per sumber). sumber: batasi ke satu kode sumber (mis. open_meteo_era5,
    openaq_pm25, open_meteo_cams); None = semua sumber (sumber TANPA SKOR ikut, sebagai seri tersendiri)."""
    out = defaultdict(list)
    if driver == "hewan":
        # hanya DataHewan MINGGUAN: kejadian bulanan (Sitrep PKH) tersebar ke semua minggu bulan itu sehingga tidak
        # dapat dipakai menaksir lag
        per = defaultdict(lambda: ({}, set(), set()))
        for r in _filter_mode(DataHewan.objects, mode).values("wilayah_id", "sumber_id", "tahun", "minggu",
                                                              "jumlah_mati_mendadak", "lab_positif"):
            o = senin(r["tahun"], r["minggu"])
            _, peristiwa, lapor = per[(r["wilayah_id"], r["sumber_id"])]
            lapor.add(o)
            if (r["jumlah_mati_mendadak"] or 0) >= 1 or (r["lab_positif"] or 0) > 0:
                peristiwa.add(o)
        for (w, _), (_, peristiwa, lapor) in per.items():
            out[w].append(L.seri_biner_hewan(peristiwa, lapor))
        return out
    if driver == "pm25":
        # satu seri per stasiun yang titiknya jatuh di kab/kota; stasiun tanpa kab/kota (di luar master) tidak dipakai.
        # Mode tidak berlaku: stasiun adalah data publik nyata.
        per = defaultdict(dict)
        qs = UdaraMingguan.objects.filter(parameter="pm25", stasiun__wilayah__isnull=False)
        if sumber:
            qs = qs.filter(stasiun__sumber_id=sumber)
        for r in qs.values(
                "stasiun_id", "stasiun__wilayah_id", "tahun", "minggu", "rerata"):
            per[(r["stasiun__wilayah_id"], r["stasiun_id"])][senin(r["tahun"], r["minggu"])] = r["rerata"]
        for (w, _), s in per.items():
            out[w].append(s)
        return out
    seri = defaultdict(dict)
    dl = _filter_mode(DataLingkungan.objects, mode)
    if sumber:
        dl = dl.filter(sumber_id=sumber)
    for r in dl.values("wilayah_id", "sumber_id", "tahun", "minggu", driver):
        if r[driver] is not None:
            seri[(r["wilayah_id"], r["sumber_id"])][senin(r["tahun"], r["minggu"])] = r[driver]
    for (w, _), s in seri.items():
        out[w].append(s)
    return out


def taksir(mode, driver, hasil, maks_lag, selisih, min_minggu, sumber=None):
    """-> (gabungan, jumlah_pasangan_seri). Setiap pasangan = (seri hasil manusia) x (seri pendorong) di wilayah yang sama."""
    h = seri_hasil(mode, HASIL[hasil])
    p = seri_pendorong(mode, driver, sumber)
    daftar = []
    for (w, sumber), sh in h.items():
        for sp in p.get(w, []):
            r = L.korelasi_silang(sp, sh, maks_lag=maks_lag, selisih=selisih, min_minggu=min_minggu)
            if r:
                daftar.append(r)
    return L.gabung_korelasi(daftar), len(daftar)


class Command(BaseCommand):
    help = ("Perkirakan lag antara pendorong (curah hujan, suhu, kejadian hewan) dan kasus manusia (ILI/SARI) dengan korelasi "
            "silang, untuk menyetel LAG_LINGKUNGAN_MINGGU / JENDELA_HEWAN_SEBELUM. Hasilnya indikasi, bukan bukti sebab-akibat.")

    def add_arguments(self, parser):
        parser.add_argument("--pendorong", choices=list(DRIVER), default="curah_hujan_mm")
        parser.add_argument("--hasil", choices=list(HASIL), default="ili")
        parser.add_argument("--maks-lag", type=int, default=8, help="Lag terbesar (minggu) yang dicoba (bawaan 8).")
        parser.add_argument("--selisih", action="store_true",
                            help="Pakai selisih minggu ke minggu untuk mengurangi pengaruh tren/musim (lebih berisik).")
        parser.add_argument("--sumber", default=None,
                            help="Batasi pendorong ke satu sumber (mis. open_meteo_era5, nasa_power, chirps_v3, openaq_pm25, "
                                 "open_meteo_cams). Bawaan: semua sumber yang ada.")
        parser.add_argument("--mode", choices=["publik", "sintetis", "gabungan"], default="publik")
        parser.add_argument("--min-minggu", type=int, default=L.MIN_MINGGU_BERSAMA,
                            help=f"Minimal minggu berpasangan per seri (bawaan {L.MIN_MINGGU_BERSAMA}).")

    def handle(self, *args, **o):
        if o["maks_lag"] < 1 or o["maks_lag"] > 26:
            raise CommandError("--maks-lag harus 1..26")
        gab, n_pasang = taksir(o["mode"], o["pendorong"], o["hasil"], o["maks_lag"], o["selisih"], o["min_minggu"], o["sumber"])
        judul = f"{DRIVER[o['pendorong']]} -> {o['hasil'].upper()} (mode {o['mode']}{', selisih' if o['selisih'] else ''})"
        self.stdout.write(self.style.MIGRATE_HEADING(f"Korelasi silang: {judul}"))
        if not gab:
            self.stdout.write(self.style.WARNING(
                f"Tidak ada pasangan seri dengan >= {o['min_minggu']} minggu berpasangan. Perpanjang riwayat "
                "(mis. ambil_data_publik nasa_power chirps --sejak 2023-01-01) atau turunkan --min-minggu."))
            return
        self.stdout.write(f"Pasangan seri (wilayah x sumber): {n_pasang}\n")
        self.stdout.write("  lag(mgg)    r       selang 95%*        minggu    seri")
        for k in sorted(gab):
            g = gab[k]
            tanda = "  <-" if k == L.lag_terbaik(gab, "mutlak") else ""
            self.stdout.write(f"  {k:>5}    {g['r']:+.3f}   [{g['ci'][0]:+.3f}, {g['ci'][1]:+.3f}]   {g['n']:>7}   {g['seri']:>5}{tanda}")
        terbaik = L.lag_terbaik(gab, "mutlak")
        self.stdout.write(f"\nLag dengan |r| terbesar: {terbaik} minggu (r = {gab[terbaik]['r']:+.3f}). Lag 0 = sama minggu.")
        self.stdout.write("* Selang 95% menganggap minggu independen sehingga terlalu sempit (seri berautokorelasi); pakai sebagai "
                          "ukuran relatif.")
        ci = gab[terbaik]["ci"]
        if abs(gab[terbaik]["r"]) < BATAS_LEMAH or ci[0] <= 0 <= ci[1]:
            self.stdout.write(self.style.WARNING(
                f"Korelasi terkuat LEMAH atau tidak berbeda dari nol (|r| < {BATAS_LEMAH} atau selang 95% mencakup 0): tidak "
                "ada bukti lag yang jelas; nilai terbesar dari beberapa lag bisa muncul karena kebetulan. Tanda <- hanya "
                "menandai nilai terbesar, bukan rekomendasi. Pertahankan pengaturan bawaan."))
        sekarang = (settings.LAG_LINGKUNGAN_MINGGU if o["pendorong"] != "hewan" else settings.JENDELA_HEWAN_SEBELUM)
        nama_param = "LAG_LINGKUNGAN_MINGGU" if o["pendorong"] != "hewan" else "JENDELA_HEWAN_SEBELUM"
        self.stdout.write(f"Pengaturan sekarang: {nama_param} = {sekarang}. Bila lag terbaik jelas lebih besar dari itu dan "
                          f"|r| memadai, pertimbangkan menaikkannya (lewat variabel lingkungan atau settings), lalu hitung ulang skor.")
        if max(g["n"] / g["seri"] for g in gab.values()) < 52:
            self.stdout.write(self.style.WARNING("Riwayat rata-rata < 1 tahun per seri: anggap hasil ini indikasi awal saja."))
