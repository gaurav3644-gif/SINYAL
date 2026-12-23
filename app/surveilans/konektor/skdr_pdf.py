"""EKSPERIMENTAL / RAPUH — Laporan mingguan SKDR (Kemenkes PHEOC) dalam PDF.

URL: https://surveilans.kemkes.go.id/assets/publikasi/
     laporan-mingguan-situasi-terkini-penyakit-infem-dan-potensial-klb-wabah-m{WW}-{YYYY}.pdf
Isi yang dibaca: halaman grafik batang "Kasus <penyakit> Berdasarkan Provinsi Tahun <YYYY>" (KUMULATIF sejak awal
tahun s.d. minggu "Data s.d M<k>"), untuk ILI, Pneumonia, ISPA, dan Suspek Flu Burung pada Manusia.
Label provinsi & angka dibaca dari posisi kata (pdfplumber): angka dipasangkan dengan nama provinsi pada baris
yang sama. Lalu MINGGUAN = selisih kumulatif dua laporan berurutan pada tahun yang sama.
- Selisih negatif (koreksi/penghapusan laporan) -> nilai dikosongkan, diberi catatan 'selisih negatif'.
- Minggu sebelumnya tidak tersedia -> nilai dikosongkan ('celah').
- Selisih = kasus yang MASUK ke SKDR di antara dua laporan (termasuk laporan terlambat), bukan onset minggu itu.

PENOMORAN MINGGU (diperbaiki 22 Okt 2026): nomor "M<k>" pada SKDR adalah minggu EPIDEMIOLOGI (Minggu-Sabtu, minggu 1 =
pekan yang memuat 4 Januari), BUKAN minggu ISO (Senin-Minggu). Buktinya: tahun 2025 punya M53 pada SKDR padahal tahun ISO
2025 hanya 52 minggu, dan data sentinel dari Kemenkes juga mulai hari Minggu. Akibatnya "M41-2026" (Minggu 11 - Sabtu 17
Okt 2026) sama dengan ISO 2026-W42. Kumulatif disimpan dengan penomoran SKDR asli (kumulatif direset per tahun SKDR), tetapi
deret MINGGUAN turunan disimpan dengan minggu ISO lewat hari Senin di pekan itu (`minggu_epi_ke_iso`). Asumsi kalender ini
sebaiknya dikonfirmasi ke PHEOC.
Tata letak PDF dapat berubah kapan saja: kegagalan parse dicatat per berkas dan tidak menghentikan konektor lain.
Lisensi: tidak dinyatakan; mohon izin tertulis Kemenkes (Ditjen P2/PHEOC) sebelum publikasi.
"""
import io
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from datetime import date, timedelta

from django.db import transaction

from ..format_bebas.wilayah import kode_provinsi, nama_provinsi
from ..models import PeriodeLaporan, SeriKonteks, SumberData
from .dasar import Konektor, TidakAda

URL_POLA = ("https://surveilans.kemkes.go.id/assets/publikasi/"
            "laporan-mingguan-situasi-terkini-penyakit-infem-dan-potensial-klb-wabah-m{w}-{y}.pdf")
LISENSI_SKDR = "Lisensi tidak dinyatakan; mohon izin tertulis Kemenkes (Ditjen P2/PHEOC) sebelum publikasi."
INDIKATOR = {  # judul di PDF (huruf kecil, awalan) -> kode indikator
    "ili": "skdr_ili", "pneumonia": "skdr_pneumonia", "ispa": "skdr_ispa",
    "suspek flu burung pada manusia": "skdr_flu_burung",
}
AWAL = (2025, 1)
RE_NAMA = re.compile(r"^[A-Z][A-Z .]+$")
RE_ANGKA = re.compile(r"^\d{1,3}(?:[.,]\d{3})*$|^\d+$")


def _awal_epi(tahun):
    """Hari Minggu awal minggu epidemiologi 1: pekan Minggu-Sabtu yang memuat 4 Januari."""
    j4 = date(tahun, 1, 4)
    return j4 - timedelta(days=(j4.weekday() + 1) % 7)


def jumlah_minggu_epi(tahun):
    """Jumlah minggu epidemiologi dalam satu tahun SKDR (52 atau 53)."""
    return (_awal_epi(tahun + 1) - _awal_epi(tahun)).days // 7


def minggu_epi_ke_iso(tahun, minggu):
    """Minggu epidemiologi SKDR (tahun, minggu) -> (tahun ISO, minggu ISO) lewat hari Senin di pekan itu.

    Contoh: (2026, 41) -> (2026, 42); (2025, 53) -> (2026, 1). Nomor di luar tahun itu -> ValueError."""
    if not 1 <= minggu <= jumlah_minggu_epi(tahun):
        raise ValueError(f"Minggu epidemiologi {tahun}-M{minggu} tidak ada (tahun {tahun} punya "
                         f"{jumlah_minggu_epi(tahun)} minggu)")
    mulai = _awal_epi(tahun) + timedelta(weeks=minggu - 1)
    t, m, _ = (mulai + timedelta(days=1)).isocalendar()
    return t, m


def _indikator(judul):
    j = judul.lower().strip()
    j = re.sub(r"^kasus\s+", "", j)
    j = re.sub(r"\s*\(.*$", "", j).strip()
    return INDIKATOR.get(j)


def halaman_provinsi(daftar_teks):
    """Indeks halaman (0-based) yang berisi grafik 'Berdasarkan Provinsi Tahun' (spasi/baris baru dinormalkan)."""
    return [i for i, t in enumerate(daftar_teks) if "Berdasarkan Provinsi Tahun" in re.sub(r"\s+", " ", t or "")]


def parse_halaman(page):
    """pdfplumber page -> (indikator|None, tahun, minggu_data, {kode_prov: nilai})."""
    W = page.width
    kata = page.extract_words(keep_blank_chars=True, x_tolerance=1.5)
    teks = " ".join(k["text"] for k in kata)
    m = re.search(r"Data s\.?d\.?\s*M\s*-?\s*(\d{1,2})\s+Tahun\s+(\d{4})", teks)
    if not m:
        return None, None, None, {}
    minggu, tahun = int(m.group(1)), int(m.group(2))
    judul = None
    for k in kata:
        if k["x0"] >= 0 and re.match(r"(?i)^kasus\s", k["text"]) and k["x1"] < W * 0.6:
            judul = k["text"]
            break
    ind = _indikator(judul or "")
    kiri = [k for k in kata if k["x0"] >= 0 and k["x1"] < W * 0.5]
    nama = [k for k in kiri if RE_NAMA.match(k["text"].strip()) and kode_provinsi(k["text"].strip())]
    angka = [k for k in kiri if RE_ANGKA.match(k["text"].strip())]
    # buang label sumbu grafik di sebelah kanan (rata kanan pada x yang sama, kelipatan bulat)
    def _v(k):
        return int(re.sub(r"[.,]", "", k["text"].strip()))
    sumbu = set()
    for k in angka:
        sejajar = [a for a in angka if abs(a["x1"] - k["x1"]) <= 1.5]
        if len(sejajar) >= 3 and all(_v(a) % 1000 == 0 for a in sejajar):
            sumbu.update(id(a) for a in sejajar)
    angka = [k for k in angka if id(k) not in sumbu]
    nilai = {}
    for n in nama:
        yc = (n["top"] + n["bottom"]) / 2
        kand = [a for a in angka if abs((a["top"] + a["bottom"]) / 2 - yc) <= 4 and a["x0"] >= n["x1"] - 2]
        if not kand:
            continue
        a = min(kand, key=lambda a: a["x0"] - n["x1"])
        kp = kode_provinsi(n["text"].strip())
        nilai[kp] = int(re.sub(r"[.,]", "", a["text"].strip()))
    return ind, tahun, minggu, nilai


def teks_halaman(isi):
    """Teks per halaman untuk mencari halaman grafik provinsi (cepat).

    Utama: pypdfium2 (ikut terpasang bersama pdfplumber, ada wheel Windows). Cadangan: pdftotext (poppler) bila ada,
    lalu pdfplumber (lambat)."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(isi)
        try:
            out = []
            for i in range(len(doc)):
                tp = doc[i].get_textpage()
                out.append(tp.get_text_range())
                tp.close()
            return out
        finally:
            doc.close()
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        d = tempfile.mkdtemp()
        try:
            f = f"{d}/laporan.pdf"
            with open(f, "wb") as fh:   # berkas ditutup dulu: Windows tidak bisa membuka berkas yang sedang terbuka
                fh.write(isi)
            teks = subprocess.run(["pdftotext", "-layout", f, "-"], capture_output=True, timeout=180).stdout
            return teks.decode("utf-8", "replace").split("\f")
        finally:
            shutil.rmtree(d, ignore_errors=True)
    import pdfplumber
    with pdfplumber.open(io.BytesIO(isi)) as pdf:
        return [p.extract_text() or "" for p in pdf.pages]


def parse_pdf(isi):
    """bytes PDF -> [(indikator, tahun, minggu, {prov: kumulatif})]."""
    import pdfplumber
    halaman = teks_halaman(isi)
    target = halaman_provinsi(halaman)
    hasil = []
    with pdfplumber.open(io.BytesIO(isi)) as pdf:
        if not target:
            # Pencari cepat tidak menemukan apa-apa (mis. pdftotext gagal membuka berkas di Windows -> teks kosong;
            # akar galat KeyError 'skdr_ili' di versi B). Ulangi dengan teks pdfplumber sebelum menyerah.
            target = halaman_provinsi([p.extract_text() or "" for p in pdf.pages])
        for i in target:
            if i >= len(pdf.pages):
                continue
            ind, t, m, nilai = parse_halaman(pdf.pages[i])
            if ind and nilai:
                hasil.append((ind, t, m, nilai))
    return hasil


def selisih_mingguan(kumulatif):
    """{(tahun, minggu): nilai_kumulatif} -> {(tahun, minggu): (nilai_mingguan|None, catatan)}."""
    out = {}
    for (t, m) in sorted(kumulatif):
        v = kumulatif[(t, m)]
        if m == 1:
            out[(t, m)] = (v, "minggu pertama tahun: kumulatif = mingguan")
            continue
        prev = kumulatif.get((t, m - 1))
        if prev is None:
            out[(t, m)] = (None, "celah: laporan minggu sebelumnya tidak tersedia")
        elif v < prev:
            out[(t, m)] = (None, f"selisih negatif ({v - prev}): koreksi/penghapusan laporan")
        else:
            out[(t, m)] = (v - prev, "selisih kumulatif (kasus masuk antar-laporan)")
    return out


class SkdrPdf(Konektor):
    kode = "skdr_pdf"
    butuh = ("pdfplumber",)
    nama = "SKDR Kemenkes — laporan mingguan PDF (provinsi, EKSPERIMENTAL)"
    sumber_data = "skdr_pdf"
    tingkat = "provinsi"
    resolusi = "mingguan (kumulatif tahunan -> selisih)"
    url_info = "https://surveilans.kemkes.go.id/publikasi"
    lisensi = LISENSI_SKDR
    eksperimental = True

    def tarik(self, ambil):
        hari_ini = date.today()
        t_now, w_now, _ = hari_ini.isocalendar()
        awal = tuple(self.sejak) if self.sejak else AWAL
        sumber = SumberData.objects.get(pk=self.sumber_data)
        n_pdf = n_gagal = n_404 = 0
        beruntun_404 = 0
        for y in range(awal[0], t_now + 1):
            w0 = awal[1] if y == awal[0] else 1
            w1 = w_now if y == t_now else 53
            for w in range(w0, w1 + 1):
                url = URL_POLA.format(w=w, y=y)
                try:
                    isi, arsip = ambil.ambil(url, timeout=120, coba=2, pakai_cache=True)
                except TidakAda:
                    n_404 += 1
                    beruntun_404 += 1
                    continue
                except Exception as e:
                    self.peringatan(f"M{w}-{y}: {e}")
                    n_gagal += 1
                    if "Timeout" in str(e) or "ConnectTimeout" in str(e) or "ConnectionError" in str(e):
                        beruntun_404 += 1
                        if beruntun_404 >= 6:
                            self.peringatan("Server tidak merespons berulang kali; tarikan SKDR dihentikan.")
                            return self._turunkan(sumber, ambil, n_pdf, n_gagal, n_404)
                    continue
                beruntun_404 = 0
                try:
                    tabel = parse_pdf(isi)
                except Exception as e:
                    self.peringatan(f"M{w}-{y}: gagal parse ({type(e).__name__}: {e})")
                    n_gagal += 1
                    continue
                if not tabel:
                    self.peringatan(f"M{w}-{y}: tidak ada grafik provinsi yang terbaca (tata letak berubah?)")
                    n_gagal += 1
                    continue
                n_pdf += 1
                objek = []
                for ind, t, m, nilai in tabel:
                    for kp, v in nilai.items():
                        objek.append(SeriKonteks(sumber=sumber, tingkat="provinsi", kode=kp, nama=nama_provinsi(kp),
                                                 indikator=ind + "_kumulatif", tahun=t, minggu=m, nilai=v,
                                                 catatan=f"dari laporan M{w}-{y}", tarikan=ambil.tarikan))
                    PeriodeLaporan.objects.update_or_create(
                        sumber=sumber, penyakit=ind, tahun=t, bulan=None, minggu=m,
                        defaults={"jumlah_baris": len(nilai), "url": url, "sha256": arsip.sha256 if arsip else "",
                                  "tarikan": ambil.tarikan, "ringkasan": {"laporan": f"M{w}-{y}"}})
                SeriKonteks.objects.bulk_create(
                    self.validasi(objek), update_conflicts=True,
                    unique_fields=["sumber", "tingkat", "kode", "indikator", "tahun", "minggu", "is_sintetis"],
                    update_fields=["nilai", "catatan", "tarikan", "nama"])
        return self._turunkan(sumber, ambil, n_pdf, n_gagal, n_404)

    def _turunkan(self, sumber, ambil, n_pdf, n_gagal, n_404):
        self.detail.update({"pdf_terbaca": n_pdf, "pdf_gagal": n_gagal, "tidak_terbit_404": n_404})
        seri = defaultdict(dict)
        for r in SeriKonteks.objects.filter(sumber=sumber, indikator__endswith="_kumulatif", is_sintetis=False):
            seri[(r.kode, r.indikator)][(r.tahun, r.minggu)] = r.nilai
        objek, negatif, tak_valid = [], 0, set()
        for (kp, ind), kum in seri.items():
            for (t, m), (v, cat) in selisih_mingguan(kum).items():
                try:
                    ti, mi = minggu_epi_ke_iso(t, m)
                except ValueError:
                    tak_valid.add((t, m))
                    continue
                negatif += cat.startswith("selisih negatif")
                objek.append(SeriKonteks(sumber=sumber, tingkat="provinsi", kode=kp, nama=nama_provinsi(kp),
                                         indikator=ind.replace("_kumulatif", ""), tahun=ti, minggu=mi, nilai=v,
                                         catatan=f"{cat}; SKDR M{m}-{t}", tarikan=ambil.tarikan))
                self.periode(f"{ti}-W{mi:02d}")
        for t, m in sorted(tak_valid):
            self.peringatan(f"SKDR M{m}-{t}: nomor minggu di luar kalender epidemiologi, dilewati")
        objek = self.validasi(objek)
        # Deret mingguan turunan selalu dihitung ulang penuh dari kumulatif: hapus dulu yang lama (termasuk baris
        # versi lama yang salah minggu karena nomor SKDR dibaca sebagai ISO), lalu simpan yang baru.
        with transaction.atomic():
            SeriKonteks.objects.filter(sumber=sumber, is_sintetis=False).exclude(
                indikator__endswith="_kumulatif").delete()
            SeriKonteks.objects.bulk_create(
                objek, batch_size=2000, update_conflicts=True,
                unique_fields=["sumber", "tingkat", "kode", "indikator", "tahun", "minggu", "is_sintetis"],
                update_fields=["nilai", "catatan", "tarikan", "nama"])
        self.detail["selisih_negatif"] = negatif
        self.baris = len(objek)
