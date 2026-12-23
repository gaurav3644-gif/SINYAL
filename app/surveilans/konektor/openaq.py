"""OpenAQ: PM2.5 stasiun pemantau dari ARSIP S3 PUBLIK (https://openaq-data-archive.s3.amazonaws.com/), tanpa kunci API.

PERAN: PEMBANDING VALIDASI. Data ini TIDAK ikut skor 0-3. Dipakai untuk (a) membandingkan PM2.5 model gridded (CAMS/MERRA-2)
bila kelak ditambahkan, (b) menguji hubungan PM2.5 dengan ILI/SARI: `manage.py perkiraan_lag --pendorong pm25`.

Format arsip (diverifikasi 22 Okt 2026 pada satu berkas): satu berkas gzip-CSV per LOKASI per HARI UTC pada
    records/csv.gz/locationid={id}/year={YYYY}/month={MM}/location-{id}-{YYYYMMDD}.csv.gz
kolom: location_id, sensors_id, location, datetime (UTC ISO), lat, lon, parameter, units, value.
Berkas yang tidak ada = tidak ada data hari itu (404, bukan galat).

Agregasi (didokumentasikan karena menentukan angkanya):
  * hari lokal = WIB (UTC+7); nilai dalam satu jam dirata-rata; HARI LENGKAP bila >= 18 jam berdata;
  * MINGGU ISO (Senin-Minggu WIB) disimpan hanya bila >= 5 hari lengkap; rerata = rata-rata rata-rata harian, maks = jam tertinggi;
  * satuan harus ug/m3 (selain itu dilewati); nilai < 0 atau > 2000 dianggap rusak dan dibuang (kabut asap ekstrem bisa ratusan).
Daftar stasiun Indonesia tidak tersedia tanpa kunci API: isi lewat `manage.py cari_stasiun_openaq` (kunci OpenAQ gratis) atau berkas JSON.
Lisensi: OpenAQ mengagregasi data dari penyedia; ketentuan dan atribusi mengikuti OpenAQ dan penyedia masing-masing
(https://docs.openaq.org/ -> Terms of Use). Cantumkan sitasi bila dipublikasikan.
"""
import csv
import gzip
import io
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from django.conf import settings

from ..models import StasiunUdara, SumberData, UdaraMingguan
from .dasar import Konektor, TidakAda

BASE = "https://openaq-data-archive.s3.amazonaws.com/records/csv.gz"
WIB = timezone(timedelta(hours=7))
MIN_JAM_HARI = 18
MIN_HARI_MINGGU = 5
NILAI_MAKS = 2000.0
SATUAN_OK = {"µg/m³", "ug/m3", "µg/m3", "μg/m³"}          # termasuk mikro simbol Yunani
LISENSI_OPENAQ = ("Sumber: OpenAQ (arsip S3 publik), mengagregasi data penyedia stasiun; ikuti ketentuan OpenAQ dan penyedia "
                  "masing-masing dan cantumkan sitasi.")


def url_hari(id_lokasi, hari_utc: date):
    return (f"{BASE}/locationid={id_lokasi}/year={hari_utc:%Y}/month={hari_utc:%m}/"
            f"location-{id_lokasi}-{hari_utc:%Y%m%d}.csv.gz")


def baca_hari(isi_gz: bytes, parameter="pm25"):
    """Berkas harian -> [(datetime_utc, nilai)] untuk satu parameter. Satuan selain ug/m3, nilai rusak, dan baris cacat dibuang."""
    try:
        teks = gzip.decompress(isi_gz).decode("utf-8-sig")
    except (OSError, EOFError) as e:
        raise ValueError(f"berkas gzip rusak: {e}") from e
    r = csv.DictReader(io.StringIO(teks))
    wajib = {"datetime", "parameter", "units", "value"}
    if not wajib <= set(r.fieldnames or []):
        raise ValueError(f"kolom tidak lengkap: {sorted(wajib - set(r.fieldnames or []))}")
    out = []
    for b in r:
        if (b.get("parameter") or "").strip().lower() != parameter:
            continue
        if (b.get("units") or "").strip() not in SATUAN_OK:
            continue
        try:
            nilai = float(b["value"])
            dt = datetime.fromisoformat(b["datetime"].replace("Z", "+00:00"))
        except (ValueError, KeyError):
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if 0 <= nilai <= NILAI_MAKS:
            out.append((dt.astimezone(timezone.utc), nilai))
    return out


def agregat_mingguan(pengukuran, minggu_lengkap=None):
    """[(datetime_utc, nilai)] -> {(tahun_iso, minggu_iso): {'rerata', 'maks', 'n_hari', 'n_jam'}}.

    minggu_lengkap: himpunan {(tahun, minggu)} yang boleh dikeluarkan (minggu yang sudah selesai); None = semua."""
    per_jam = defaultdict(list)
    for dt, v in pengukuran:
        lokal = dt.astimezone(WIB)
        per_jam[(lokal.date(), lokal.hour)].append(v)
    per_hari = defaultdict(dict)
    for (hari, jam), v in per_jam.items():
        per_hari[hari][jam] = sum(v) / len(v)
    minggu = defaultdict(list)
    for hari, jam in per_hari.items():
        if len(jam) >= MIN_JAM_HARI:
            t, m, _ = hari.isocalendar()
            minggu[(t, m)].append((sum(jam.values()) / len(jam), max(jam.values()), len(jam)))
    out = {}
    for k, hari in minggu.items():
        if len(hari) < MIN_HARI_MINGGU or (minggu_lengkap is not None and k not in minggu_lengkap):
            continue
        out[k] = {"rerata": sum(h[0] for h in hari) / len(hari), "maks": max(h[1] for h in hari),
                  "n_hari": len(hari), "n_jam": sum(h[2] for h in hari)}
    return out


def minggu_selesai(hari_ini_wib: date, n):
    """n minggu ISO terakhir yang SELURUH harinya (Senin-Minggu WIB) sudah lewat -> [(tahun, minggu)] urut naik."""
    senin_ini = hari_ini_wib - timedelta(days=hari_ini_wib.weekday())
    out = []
    for k in range(n, 0, -1):
        t, m, _ = (senin_ini - timedelta(weeks=k)).isocalendar()
        out.append((t, m))
    return out


class OpenAQ(Konektor):
    kode = "openaq_pm25"
    nama = "OpenAQ — PM2.5 stasiun pemantau (arsip S3 publik; pembanding validasi, tidak ikut skor)"
    sumber_data = "openaq_pm25"
    tingkat = "stasiun"
    resolusi = "jam -> mingguan (WIB)"
    url_info = "https://openaq.org/"
    lisensi = LISENSI_OPENAQ

    def tarik(self, ambil):
        sumber = SumberData.objects.get(pk=self.sumber_data)
        stasiun = list(StasiunUdara.objects.filter(sumber=sumber, aktif=True))
        if not stasiun:
            self.peringatan("Belum ada stasiun: jalankan `manage.py cari_stasiun_openaq` (kunci OpenAQ gratis) atau "
                            "`--dari-berkas daftar.json`.")
            return
        ambil.jeda = float(getattr(settings, "OPENAQ_JEDA_DETIK", 0.1))     # bucket publik S3; tetap sopan
        n_awal = int(getattr(settings, "OPENAQ_MINGGU_AWAL", 12))
        hari_ini = self.opsi.get("hari_ini") or datetime.now(WIB).date()      # opsi hari_ini: untuk uji
        daftar = minggu_selesai(hari_ini, n_awal)
        if self.sejak:
            daftar = [k for k in daftar if k >= tuple(self.sejak)] or daftar
        paksa = bool(self.opsi.get("paksa"))
        n_stasiun = n_berkas = n_404 = 0
        for st in stasiun:
            sudah = set() if paksa else set(UdaraMingguan.objects.filter(stasiun=st, parameter="pm25").values_list("tahun", "minggu"))
            # minggu yang sudah tersimpan dan bukan 2 minggu terakhir tidak diambil lagi
            perlu = [k for k in daftar if k not in sudah or k in daftar[-2:]]
            if not perlu:
                continue
            pengukuran, vistos, putus = [], set(), False
            for (tw, mw) in perlu:                      # hanya minggu yang perlu; hari batas dipakai bersama (cache vistos)
                if putus:
                    break
                senin = date.fromisocalendar(tw, mw, 1)
                hari = senin - timedelta(days=1)         # WIB = UTC+7: Senin 00:00 WIB = Minggu 17:00 UTC
                while hari <= senin + timedelta(days=6):
                    if hari not in vistos:
                        vistos.add(hari)
                        try:
                            isi, _ = ambil.ambil(url_hari(st.id_sumber, hari), timeout=60, coba=2, arsipkan=False)
                            n_berkas += 1
                            try:
                                pengukuran += baca_hari(isi)
                            except ValueError as e:
                                self.peringatan(f"{st.id_sumber} {hari}: {e}")
                        except TidakAda:
                            n_404 += 1
                        except Exception as e:
                            self.peringatan(f"{st.id_sumber} {hari}: {e}")
                            if "Timeout" in str(e) or "ConnectionError" in str(e):
                                putus = True
                                break
                    hari += timedelta(days=1)
            agg = agregat_mingguan(pengukuran, set(perlu))
            n_stasiun += 1
            if not agg:
                continue
            for (t, m), a in agg.items():
                UdaraMingguan.objects.update_or_create(
                    stasiun=st, tahun=t, minggu=m, parameter="pm25",
                    defaults={"rerata": round(a["rerata"], 2), "maks": round(a["maks"], 2), "n_hari": a["n_hari"], "n_jam": a["n_jam"]})
                self.periode(f"{t}-W{m:02d}")
            self.baris += len(agg)
            terakhir = max(date.fromisocalendar(t, m, 7) for t, m in agg)
            if not st.data_terakhir or terakhir > st.data_terakhir:
                st.data_terakhir = terakhir
                st.save(update_fields=["data_terakhir"])
        self.detail.update({"stasiun_diperiksa": n_stasiun, "berkas_terbaca": n_berkas, "hari_tanpa_berkas": n_404})
