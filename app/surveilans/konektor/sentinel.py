"""Sentinel ILI (Puskesmas) dan SARI (rumah sakit) dari situs "Surveilans ILI-SARI dan COVID-19".

Sumber: spreadsheet Google publik, satu per lokasi, tab WEEKLY (lihat sentinel_lokasi.py). Diambil lewat endpoint
CSV berdasarkan NAMA tab (`/gviz/tq?tqx=out:csv&sheet=WEEKLY`), karena ID tab (gid) berbeda di tiap berkas.

Yang SUDAH diverifikasi pada contoh asli (Puskesmas Padasuka, RSUP Hasan Sadikin; 22 Okt 2026):
  * Isinya agregat mingguan tanpa data pribadi: kasus ILI/SARI per kelompok umur + total, penyebut (kunjungan rawat
    jalan atau rawat inap), dan spesimen.
  * Minggu pada berkas dimulai hari MINGGU (`week_start` = Minggu, `week_end` = Sabtu), bukan Senin seperti ISO.
    Minggu ISO dihitung dari hari SENIN di dalam rentang itu (`week_start` + 1 hari), sehingga "week 36" yang dimulai
    6 Sep 2026 menjadi ISO 2026-W37. Enam dari tujuh hari rentang itu jatuh di minggu ISO tersebut.
  * Minggu yang sama bisa muncul lebih dari sekali (revisi). `is_latest`/`revision_no` kosong dan `timestamp` memakai
    TIGA format campuran dalam satu berkas (`2026-03-31 15:50:57`, `27/01/2026`, `1/19/2026` bergaya Amerika), sehingga
    tidak dapat dipercaya untuk mengurutkan. Dipakai BARIS TERBAWAH di sheet (formulir menambah baris di bawah);
    contoh RS Hasan Sadikin minggu mulai 11 Jan 2026: 0 lalu 16 pada tanggal sama -> dipakai 16.
  * gviz diam-diam mengembalikan tab pertama bila nama tab tidak ada; karena itu kolom wajib dan `site_id` diperiksa.

Yang perlu diketahui saat memakai datanya:
  * Ini data SENTINEL per fasilitas, bukan jumlah kasus seluruh kab/kota. Beberapa fasilitas di kab/kota yang sama
    dijumlahkan (kasus dan spesimen); minggu tempat satu fasilitas belum melapor membuat jumlahnya lebih rendah.
  * Penyebut (kunjungan/rawat inap) tidak disimpan di DataManusia; yang disimpan kasus ILI/SARI dan spesimen.
  * Riwayat dimulai Januari 2026, sehingga skor memakai aturan tren 4 minggu sampai riwayat dua tahun terkumpul.
  * BKK (Balai Kekarantinaan Kesehatan, pintu masuk negara) sengaja tidak diambil.
Lisensi: halaman sumber tidak mencantumkan syarat pakai. Mohon izin tertulis dari pengelola sebelum dipublikasikan.
"""
import csv
import io
from collections import defaultdict
from datetime import datetime, timedelta

from django.db import transaction

from ..models import DataManusia, SumberData, Wilayah
from .dasar import Konektor, TidakAda
from .sentinel_lokasi import PKM, RS

URL = "https://docs.google.com/spreadsheets/d/{id}/gviz/tq?tqx=out:csv&sheet=WEEKLY"
URL_INFO = "https://sites.google.com/view/surveilans-ili-sari/publikasi/data_2"
LISENSI_SENTINEL = ("Sumber: situs Surveilans ILI-SARI dan COVID-19 (Kemenkes), folder data sentinel Google Drive. "
                    "Syarat pakai tidak dicantumkan; mohon izin tertulis pengelola sebelum publikasi.")

KOLOM_PKM = {"kasus": "cases_ILI_total", "spesimen": "specimen_ILI_total"}
KOLOM_RS = {"kasus": "cases_sari_total", "spesimen": "spec_sari_total"}
KOLOM_UMUM = ("site_id", "year", "week", "week_start")


def _angka(v):
    v = (v or "").strip()
    if not v:
        return None
    try:
        f = float(v.replace(",", "."))
    except ValueError:
        return None
    return int(f) if f >= 0 and f == int(f) else None


def _tanggal(v):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime((v or "").strip(), fmt).date()
        except ValueError:
            continue
    return None


def minggu_iso(week_start):
    """`week_start` (hari Minggu) -> (tahun ISO, minggu ISO) dari hari Senin berikutnya. Bukan Minggu -> ValueError."""
    if week_start.isoweekday() != 7:
        raise ValueError(f"week_start {week_start} bukan hari Minggu")
    t, m, _ = (week_start + timedelta(days=1)).isocalendar()
    return t, m


def parse_weekly(isi, site_id, kolom):
    """CSV tab WEEKLY satu lokasi -> ({(tahun, minggu): {'kasus': n, 'spesimen': n}}, [peringatan]).

    Kolom wajib hilang / site_id tidak cocok -> ValueError (kemungkinan tab salah atau format berubah).
    Baris revisi ganda: dipakai baris terbawah. Sel kosong = None (bukan nol).
    """
    teks = isi.decode("utf-8-sig") if isinstance(isi, bytes) else isi
    r = csv.DictReader(io.StringIO(teks))
    ada = set(r.fieldnames or [])
    hilang = sorted((set(KOLOM_UMUM) | set(kolom.values())) - ada)
    if hilang:
        raise ValueError(f"kolom tidak ada: {hilang} (tab WEEKLY salah atau format berubah; awal isi {teks[:60]!r})")
    peringatan, terbaru, n_cocok = [], {}, 0
    for baris in r:
        if (baris.get("site_id") or "").strip() != site_id:
            if (baris.get("site_id") or "").strip():
                peringatan.append(f"site_id '{baris['site_id']}' di berkas {site_id} dilewati")
            continue
        n_cocok += 1
        ws = _tanggal(baris.get("week_start"))
        if ws is None:
            peringatan.append(f"week_start '{baris.get('week_start')}' tidak terbaca")
            continue
        try:
            kunci = minggu_iso(ws)
        except ValueError as e:
            peringatan.append(str(e))
            continue
        terbaru[kunci] = baris      # baris yang lebih bawah menimpa (revisi)
    if n_cocok == 0:
        raise ValueError(f"tidak ada baris dengan site_id {site_id} (tab/berkas salah?)")
    hasil = {}
    for kunci, b in terbaru.items():
        d = {k: _angka(b.get(kol)) for k, kol in kolom.items()}
        if d["kasus"] is None and d["spesimen"] is None:
            continue
        hasil[kunci] = d
    return hasil, peringatan


def jumlahkan_per_wilayah(per_lokasi):
    """per_lokasi: [(kode_wilayah, {(t, m): {'kasus', 'spesimen'}}), ...] ->
    {(kode, t, m): {'kasus', 'spesimen', 'lokasi'}}; nilai None dilewati, lokasi = jumlah fasilitas yang melapor."""
    agregat = defaultdict(lambda: {"kasus": None, "spesimen": None, "lokasi": 0})
    for kode, seri in per_lokasi:
        for (t, m), d in seri.items():
            a = agregat[(kode, t, m)]
            a["lokasi"] += 1
            for k in ("kasus", "spesimen"):
                if d[k] is not None:
                    a[k] = (a[k] or 0) + d[k]
    return dict(agregat)


class _Sentinel(Konektor):
    tingkat = "kabupaten"
    resolusi = "mingguan (ISO, dari minggu Minggu-Sabtu sumber)"
    url_info = URL_INFO
    lisensi = LISENSI_SENTINEL
    lokasi = ()
    kolom = {}
    isi_field = ""   # field DataManusia untuk kasus: jumlah_ili / jumlah_sari

    def tarik(self, ambil):
        sumber = SumberData.objects.get(pk=self.sumber_data)
        master = set(Wilayah.objects.values_list("kode", flat=True))
        per_lokasi, tanpa_master, gagal = [], [], 0
        for site_id, nama, sheet_id, kode, catatan in self.lokasi:
            if kode not in master:
                tanpa_master.append(f"{site_id} ({nama}) -> {kode}")
                continue
            try:
                isi, _ = ambil.ambil(URL.format(id=sheet_id), timeout=60)
                seri, warn = parse_weekly(isi, site_id, self.kolom)
            except TidakAda as e:
                gagal += 1
                self.peringatan(f"{site_id}: tidak ada ({e})")
                continue
            except Exception as e:
                gagal += 1
                self.peringatan(f"{site_id}: {e}")
                continue
            for w in warn[:2]:
                self.peringatan(f"{site_id}: {w}")
            if self.sejak:
                seri = {k: v for k, v in seri.items() if k >= tuple(self.sejak)}
            per_lokasi.append((kode, seri))
        agregat = jumlahkan_per_wilayah(per_lokasi)
        objek = []
        for (kode, t, m), a in sorted(agregat.items()):
            nilai = {self.isi_field: a["kasus"], "spesimen_diperiksa": a["spesimen"]}
            objek.append(DataManusia(wilayah_id=kode, tahun=t, minggu=m, sumber=sumber, is_sintetis=False, **nilai))
            self.periode(f"{t}-W{m:02d}")
        objek = self.validasi(objek)
        with transaction.atomic():
            DataManusia.objects.bulk_create(
                objek, batch_size=2000, update_conflicts=True,
                unique_fields=["wilayah", "tahun", "minggu", "sumber", "is_sintetis"],
                update_fields=[self.isi_field, "spesimen_diperiksa"])
        self.baris = len(objek)
        self.detail.update({"lokasi_diminta": len(self.lokasi), "lokasi_terbaca": len(per_lokasi), "lokasi_gagal": gagal,
                            "kab_kota": len({k for k, _, _ in agregat}), "di_luar_master": tanpa_master[:20],
                            "n_di_luar_master": len(tanpa_master)})
        if tanpa_master:
            self.peringatan(f"{len(tanpa_master)} lokasi dilewati karena kab/kota belum ada di master wilayah "
                            f"(master wilayah belum memuat kab/kota itu; jalankan muat_wilayah)")


class SentinelPKM(_Sentinel):
    kode = "sentinel_pkm"
    nama = "Sentinel ILI Puskesmas (situs Surveilans ILI-SARI)"
    sumber_data = "sentinel_pkm"
    lokasi = PKM
    kolom = KOLOM_PKM
    isi_field = "jumlah_ili"


class SentinelRS(_Sentinel):
    kode = "sentinel_rs"
    nama = "Sentinel SARI rumah sakit (situs Surveilans ILI-SARI)"
    sumber_data = "sentinel_rs"
    lokasi = RS
    kolom = KOLOM_RS
    isi_field = "jumlah_sari"
