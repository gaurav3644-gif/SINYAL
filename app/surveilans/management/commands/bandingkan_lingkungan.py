import json

from django.core.management.base import BaseCommand

from surveilans import perbandingan as P


def f(v, d=2):
    return "-" if v is None else f"{v:.{d}f}"


class Command(BaseCommand):
    help = ("Bandingkan sumber lingkungan pada kab/kota-minggu yang sama: ERA5 (Open-Meteo) vs NASA POWER vs CHIRPS, dan PM2.5 model "
            "CAMS vs stasiun OpenAQ. Hanya membaca DB; tidak mengubah skor.")

    def add_arguments(self, parser):
        parser.add_argument("--provinsi", default="", help="Batasi ke kode provinsi, dipisah koma (mis. 32,36,62).")
        parser.add_argument("--json", action="store_true", help="Keluarkan JSON.")

    def handle(self, *args, **o):
        prov = [p.strip() for p in o["provinsi"].split(",") if p.strip()] or None
        hasil = P.jalankan(provinsi=prov)
        if o["json"]:
            self.stdout.write(json.dumps(hasil, ensure_ascii=False, indent=1))
            return
        self.stdout.write(self.style.MIGRATE_HEADING("Perbandingan sumber lingkungan (data publik nyata)"))
        for h in hasil:
            self.stdout.write(f"\n{h['judul']}   [{h['a']} vs {h['b']}]")
            if not h["n"]:
                self.stdout.write(f"  Tidak ada kab-minggu yang sama (A: {h['n_a']}, B: {h['n_b']}). "
                                  "Tarik kedua sumber untuk wilayah/periode yang sama.")
                continue
            self.stdout.write(f"  pasangan {h['n']} kab-minggu di {h['n_wilayah']} kab/kota")
            self.stdout.write(f"  r {f(h['r'])}   r_anomali {f(h['r_anomali'])}   rho {f(h['rho'])}")
            self.stdout.write(f"  bias (A-B) {f(h['bias'])}   rasio A/B {f(h['rasio'])}   MAE {f(h['mae'])}   RMSE {f(h['rmse'])}")
            if h["n"] < 30 or h["n_wilayah"] < 3:
                self.stdout.write(self.style.WARNING("  Sampel kecil: jangan menyimpulkan apa pun dari angka ini."))
            elif h["r_anomali"] is not None and h["r_anomali"] >= 0.8 and abs((h["rasio"] or 1) - 1) > 0.2:
                self.stdout.write(self.style.WARNING("  Pola searah tetapi level berbeda (>20%): jangan dicampur dalam satu baseline."))
        self.stdout.write("\nCatatan: perbedaan resolusi grid (ERA5 0,25°, MERRA-2 0,5x0,625°, CHIRPS 0,05°) dan elevasi menimbulkan "
                          "bias suhu/hujan; CAMS adalah model, OpenAQ sensor titik: keduanya tidak mewakili paparan penduduk.")
