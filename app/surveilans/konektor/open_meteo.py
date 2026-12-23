"""Open-Meteo (https://open-meteo.com/): dua konektor tanpa kunci API.

  open_meteo_era5  ERA5 (reanalisis ECMWF, grid 0,25°): suhu 2 m, kelembapan relatif, curah hujan HARIAN -> mingguan ISO.
                   Disimpan di DataLingkungan (sumber 'open_meteo_era5') sebagai sumber lingkungan TERPISAH dari NASA POWER/CHIRPS.
                   TIDAK ikut skor bawaan (settings.SUMBER_TANPA_SKOR): dipakai untuk membandingkan sumber (`manage.py
                   bandingkan_lingkungan`) dan, bila disahkan, sebagai pengganti/cadangan sumber lain.
  open_meteo_cams  PM2.5 model CAMS (resolusi asli ~0,4°, disajikan di grid 0,1°; satuan ug/m3, JAM -> mingguan WIB; data mulai 2023-01-01).
                   Disimpan sebagai 'stasiun virtual' per kab/kota (StasiunUdara sumber 'open_meteo_cams', id = kode wilayah) dan
                   UdaraMingguan, dengan aturan agregasi yang SAMA dengan OpenAQ (hari >= 18 jam, minggu >= 5 hari). PEMBANDING
                   VALIDASI: tidak ikut skor. Ini keluaran MODEL kasar, bukan pengukuran; saat kabut asap ekstrem dapat menyimpang jauh.

Format respons (diverifikasi 22 Okt 2026): satu lokasi -> objek; banyak lokasi (latitude=a,b&longitude=x,y) -> LIST objek berurutan
sesuai permintaan, tiap objek memuat latitude/longitude grid yang dipakai dan blok `daily` atau `hourly` (waktu ISO tanpa zona
dalam zona waktu yang diminta).

Ketentuan (diverifikasi dari open-meteo.com/en/terms, 22 Okt 2026): API gratis hanya untuk NONKOMERSIAL, < 10.000 panggilan/hari,
5.000/jam, 600/menit (300.000/bulan), lisensi data CC BY 4.0 (cantumkan atribusi). Permintaan besar dihitung berbobot (lokasi x
hari/14 x variabel/10); konektor memperkirakan biaya itu dan berhenti di settings.OPEN_METEO_BATAS_HARIAN lalu dapat dilanjutkan
keesokan harinya (per kab/kota melanjutkan dari minggu terakhir tersimpan). Perkiraan biaya adalah taksiran, bukan angka resmi.
"""
import json
import time
from collections import defaultdict
from datetime import date, datetime, timedelta

from django.conf import settings
from django.utils import timezone as dj_tz

from ..models import DataLingkungan, StasiunUdara, SumberData, TarikanData, UdaraMingguan, Wilayah
from .dasar import GagalAmbil, Konektor
from .openaq import WIB, agregat_mingguan

URL_ERA5 = "https://archive-api.open-meteo.com/v1/archive"
URL_CAMS = "https://air-quality-api.open-meteo.com/v1/air-quality"
ATRIBUSI = ("Weather data by Open-Meteo.com (CC BY 4.0). ERA5: contains modified Copernicus Climate Change Service information; "
            "CAMS: contains modified Copernicus Atmosphere Monitoring Service information. Gratis hanya untuk penggunaan nonkomersial.")
GRID_ERA5 = 0.25
GRID_CAMS = 0.1            # grid yang DISAJIKAN API (diverifikasi: lokasi di-snap ke kelipatan 0,1°); resolusi asli model CAMS global ~0,4°
NILAI_MAKS_CAMS = 5000.0   # keluaran model (bukan sensor rusak): batas atas longgar; kabut asap ekstrem mendekati ribuan ug/m3
MIN_HARI = 5
TUMPANG_HARI = 14           # unduh ulang 2 minggu terakhir yang sudah tersimpan (ERA5T/CAMS dapat direvisi)
CAMS_AWAL = date(2023, 1, 1)


def senin(tahun, minggu):
    return date.fromisocalendar(tahun, minggu, 1)


def sel_grid(lat, lon, langkah):
    return (round(lat / langkah), round(lon / langkah))


def perkiraan_biaya(n_lokasi, n_hari, n_variabel):
    """Taksiran 'panggilan' berbobot Open-Meteo: lokasi x max(1, hari/14) x max(1, variabel/10).
    Konservatif (dari ingatan dokumentasi, bukan angka resmi); dipakai hanya untuk menahan diri di bawah batas harian."""
    return n_lokasi * max(1.0, n_hari / 14) * max(1.0, n_variabel / 10)


def biaya_hari_ini(kode_konektor=("open_meteo_era5", "open_meteo_cams")):
    """Jumlah biaya (taksiran) tarikan Open-Meteo yang dimulai hari ini (zona waktu server)."""
    awal = dj_tz.localtime(dj_tz.now()).replace(hour=0, minute=0, second=0, microsecond=0)
    total = 0.0
    for t in TarikanData.objects.filter(konektor__in=kode_konektor, mulai__gte=awal):
        total += float((t.detail or {}).get("biaya_perkiraan", 0) or 0)
    return total


class ResponsTerpotong(GagalAmbil):
    """HTTP 200 tetapi JSON terpotong (timeout sisi server pada permintaan besar): diulang dengan kelompok lebih kecil."""


def baca_daftar(isi):
    """Respons -> list objek per lokasi. Galat API ({'error': true, 'reason': ...}) -> GagalAmbil."""
    try:
        d = json.loads(isi)
    except ValueError as e:         # server memutus aliran di tengah (HTTP 200 + "Unexpected error while streaming data")
        raise ResponsTerpotong(f"Open-Meteo: respons bukan JSON utuh (ujung: {bytes(isi[-60:])!r})") from e
    if isinstance(d, dict):
        if d.get("error"):
            raise GagalAmbil(f"Open-Meteo: {d.get('reason', 'galat tanpa alasan')}")
        d = [d]
    if not isinstance(d, list):
        raise GagalAmbil("Open-Meteo: bentuk respons tidak dikenal")
    for o in d:
        if isinstance(o, dict) and o.get("error"):
            raise GagalAmbil(f"Open-Meteo: {o.get('reason', 'galat')}")
    return d


def harian_era5(blok):
    """blok['daily'] -> {date: {'suhu','rh','hujan'}} (nilai null dibuang per variabel)."""
    h = (blok or {}).get("daily") or {}
    out = {}
    peta = {"suhu": "temperature_2m_mean", "rh": "relative_humidity_2m_mean", "hujan": "precipitation_sum"}
    for i, t in enumerate(h.get("time") or []):
        d = date.fromisoformat(t[:10])
        for k, nama in peta.items():
            seri = h.get(nama) or []
            if i < len(seri) and seri[i] is not None:
                out.setdefault(d, {})[k] = float(seri[i])
    return out


def mingguan_era5(harian):
    """{date: {...}} -> {(tahun, minggu): {'suhu','rh','hujan','hari'}}; suhu/rh bila >= 5 hari, hujan (jumlah) hanya bila 7 hari lengkap."""
    kel = defaultdict(lambda: {"suhu": [], "rh": [], "hujan": []})
    for d, v in harian.items():
        t, m, _ = d.isocalendar()
        for k in ("suhu", "rh", "hujan"):
            if k in v:
                kel[(t, m)][k].append(v[k])
    out = {}
    for k, v in kel.items():
        n = len(v["suhu"])
        if n < MIN_HARI:
            continue
        out[k] = {"suhu": round(sum(v["suhu"]) / n, 2),
                  "rh": round(sum(v["rh"]) / len(v["rh"]), 1) if len(v["rh"]) >= MIN_HARI else None,
                  "hujan": round(sum(v["hujan"]), 2) if len(v["hujan"]) == 7 else None,
                  "hari": n}
    return out


def pengukuran_cams(blok):
    """blok['hourly'] (zona WIB, waktu tanpa zona) -> [(datetime_utc, ug/m3)]; null dan nilai di luar 0..5000 dibuang."""
    h = (blok or {}).get("hourly") or {}
    nilai = h.get("pm2_5") or []
    out = []
    for i, t in enumerate(h.get("time") or []):
        if i >= len(nilai) or nilai[i] is None:
            continue
        v = float(nilai[i])
        if 0 <= v <= NILAI_MAKS_CAMS:
            out.append((datetime.fromisoformat(t).replace(tzinfo=WIB), v))
    return out


def minggu_lengkap(mulai, akhir):
    """Himpunan {(tahun, minggu)} yang Senin-Minggunya seluruhnya berada di mulai..akhir."""
    out, d = set(), mulai + timedelta(days=(7 - mulai.weekday()) % 7)
    while d + timedelta(days=6) <= akhir:
        t, m, _ = d.isocalendar()
        out.add((t, m))
        d += timedelta(days=7)
    return out


class _OpenMeteo(Konektor):
    tingkat = "kabupaten"
    url_info = "https://open-meteo.com/"
    lisensi = ATRIBUSI
    grid = GRID_ERA5
    variabel = 1
    url = URL_ERA5

    def _hari_ini(self):
        return self.opsi.get("hari_ini") or datetime.now(WIB).date()

    def _wilayah(self):
        wil = list(Wilayah.objects.exclude(titik_lat=None))
        if settings.KONEKTOR_PROVINSI:
            wil = [w for w in wil if w.kode[:2] in settings.KONEKTOR_PROVINSI]
        if self.opsi.get("wilayah"):
            wil = [w for w in wil if w.kode in self.opsi["wilayah"]]
        return wil

    def _awal(self):
        raise NotImplementedError

    def _batch(self, wil, terakhir):
        """-> (list batch, akhir). Batch = (mulai, [(sel, anggota)]) dengan mulai sama; wilayah dikelompokkan per sel grid.
        terakhir: {kode wilayah: (tahun, minggu) terakhir tersimpan}. Wilayah yang sudah mutakhir dilewati."""
        akhir = self._hari_ini() - timedelta(days=1)
        awal = senin(*self.sejak) if self.sejak else self._awal()
        paksa = bool(self.opsi.get("paksa")) or bool(self.sejak)
        sel = defaultdict(list)
        mulai_sel = {}
        for w in wil:
            m = awal
            if not paksa and w.kode in terakhir:
                m = max(awal, senin(*terakhir[w.kode]) - timedelta(days=TUMPANG_HARI))
            if m > akhir:
                continue
            k = sel_grid(w.titik_lat, w.titik_lon, self.grid)
            sel[k].append(w)
            mulai_sel[k] = min(mulai_sel.get(k, m), m)
        per_mulai = defaultdict(list)
        for k, m in mulai_sel.items():
            per_mulai[m].append((k, sel[k]))
        besar = max(1, int(getattr(settings, "OPEN_METEO_LOKASI", 10)))
        batch = []
        for m in sorted(per_mulai):
            daftar = sorted(per_mulai[m], key=lambda x: x[0])
            batch += [(m, daftar[i:i + besar]) for i in range(0, len(daftar), besar)]
        return batch, akhir

    def _minta(self, ambil, batch, akhir, parameter):
        mulai, daftar = batch
        w0 = [a[0] for _, a in daftar]
        params = {"latitude": ",".join(f"{w.titik_lat:.4f}" for w in w0),
                  "longitude": ",".join(f"{w.titik_lon:.4f}" for w in w0),
                  "start_date": mulai.isoformat(), "end_date": akhir.isoformat(), "timezone": "Asia/Jakarta", **parameter}
        isi, _ = ambil.ambil(self.url, params=params, timeout=180, coba=3)
        blok = baca_daftar(isi)
        if len(blok) != len(daftar):
            raise GagalAmbil(f"Open-Meteo mengembalikan {len(blok)} lokasi, diminta {len(daftar)}")
        return blok

    _tidur = staticmethod(time.sleep)          # diganti pada uji

    def _atur_laju(self, riwayat, c):
        """Batas per JAM (bawaan 4500 dari 5.000 yang diizinkan) dengan jendela bergulir: tidur bila permintaan berikutnya melampauinya.
        Permintaan besar (puluhan lokasi x ratusan hari) bernilai ratusan 'panggilan', jadi laju per jam, bukan per hari, yang menahan."""
        batas = float(getattr(settings, "OPEN_METEO_BATAS_JAM", 4500))
        while True:
            sekarang = time.monotonic()
            riwayat[:] = [(w, x) for w, x in riwayat if sekarang - w < 3600]
            if sum(x for _, x in riwayat) + c <= batas or not riwayat:
                return
            tunggu = 3600 - (sekarang - riwayat[0][0]) + 1
            self.detail["detik_menunggu"] = round(self.detail.get("detik_menunggu", 0) + tunggu)
            self._tidur(max(1.0, tunggu))

    def _jalankan_batch(self, ambil, batches, akhir, parameter, simpan):
        batas = float(self.opsi.get("batas") or getattr(settings, "OPEN_METEO_BATAS_HARIAN", 8000))
        terpakai = biaya_hari_ini()
        biaya = 0.0
        selesai = dilewati = 0
        ambil.jeda = float(getattr(settings, "OPEN_METEO_JEDA_DETIK", 1.0))
        antrean = list(batches)
        riwayat, sudah_429 = [], False
        while antrean:
            b = antrean.pop(0)
            mulai, daftar = b
            c = perkiraan_biaya(len(daftar), (akhir - mulai).days + 1, self.variabel)
            if terpakai + biaya + c > batas:
                dilewati = len(antrean) + 1
                self.peringatan(f"Anggaran harian Open-Meteo (taksiran {terpakai + biaya:.0f} dari {batas:.0f}) tercapai: "
                                f"{dilewati} kelompok lokasi belum diambil. Jalankan ulang besok; "
                                "kab/kota yang sudah tersimpan dilanjutkan dari minggu terakhirnya.")
                break
            self._atur_laju(riwayat, c)
            try:
                blok = self._minta(ambil, b, akhir, parameter)
                sudah_429 = False
            except ResponsTerpotong as e:
                riwayat.append((time.monotonic(), c))
                biaya += c                      # server sudah bekerja; tetap dihitung
                if len(daftar) > 1:             # bagi dua dan ulang
                    tengah = len(daftar) // 2
                    antrean = [(mulai, daftar[:tengah]), (mulai, daftar[tengah:])] + antrean
                    self.detail["kelompok_dibagi"] = self.detail.get("kelompok_dibagi", 0) + 1
                else:
                    self.peringatan(f"lokasi {daftar[0][1][0].kode}: {e}")
                continue
            except GagalAmbil as e:
                if ("429" in str(e) or "limit" in str(e).lower()) and not sudah_429:
                    # batas menit/jam kemungkinan terlampaui (termasuk pemakaian di luar proses ini): tunggu lalu coba sekali lagi
                    sudah_429 = True
                    self.detail["jeda_429"] = self.detail.get("jeda_429", 0) + 1
                    self._tidur(float(getattr(settings, "OPEN_METEO_TUNGGU_429", 150)))
                    antrean.insert(0, b)
                    continue
                self.peringatan(f"kelompok ({daftar[0][1][0].kode}...): {e}")
                if "429" in str(e) or "limit" in str(e).lower():
                    dilewati = len(antrean) + 1
                    break
                continue
            riwayat.append((time.monotonic(), c))
            biaya += c
            simpan(b, blok, akhir)
            selesai += 1
        self.detail.update({"biaya_perkiraan": round(biaya, 1), "batas": batas, "kelompok_selesai": selesai,
                            "kelompok_dilewati": dilewati, "kelompok_total": len(batches)})


class OpenMeteoERA5(_OpenMeteo):
    kode = "open_meteo_era5"
    nama = "Open-Meteo — ERA5 suhu, kelembapan, curah hujan (grid 0,25°; tidak ikut skor)"
    sumber_data = "open_meteo_era5"
    resolusi = "harian -> mingguan"
    grid = GRID_ERA5
    variabel = 3
    url = URL_ERA5

    def _awal(self):
        return date.fromisoformat(getattr(settings, "OPEN_METEO_AWAL", "2025-01-01"))

    def tarik(self, ambil):
        sumber = SumberData.objects.get(pk=self.sumber_data)
        wil = self._wilayah()
        terakhir = {}
        for k, t, m in DataLingkungan.objects.filter(sumber=sumber, is_sintetis=False).values_list("wilayah_id", "tahun", "minggu"):
            if (t, m) > terakhir.get(k, (0, 0)):
                terakhir[k] = (t, m)
        batches, akhir = self._batch(wil, terakhir)
        self.detail.update({"kab": len(wil), "sel_grid": sum(len(d) for _, d in batches)})

        def simpan(b, blok, akhir):
            objek = []
            for (sel, anggota), isi in zip(b[1], blok):
                try:
                    mg = mingguan_era5(harian_era5(isi))
                except (ValueError, TypeError) as e:
                    self.peringatan(f"sel {sel}: {e}")
                    continue
                for w in anggota:
                    for (t, m), v in mg.items():
                        objek.append(DataLingkungan(wilayah=w, tahun=t, minggu=m, sumber=sumber, suhu_rata_c=v["suhu"],
                                                    kelembapan_rh=v["rh"], curah_hujan_mm=v["hujan"], hari_data=v["hari"],
                                                    is_sintetis=False))
                        self.periode(f"{t}-W{m:02d}")
            objek = self.validasi(objek)
            DataLingkungan.objects.bulk_create(
                objek, batch_size=2000, update_conflicts=True,
                unique_fields=["wilayah", "tahun", "minggu", "sumber", "is_sintetis"],
                update_fields=["suhu_rata_c", "kelembapan_rh", "curah_hujan_mm", "hari_data"])
            self.baris += len(objek)

        self._jalankan_batch(ambil, batches, akhir, {
            "daily": "temperature_2m_mean,precipitation_sum,relative_humidity_2m_mean", "models": "era5"}, simpan)


class OpenMeteoCAMS(_OpenMeteo):
    kode = "open_meteo_cams"
    nama = "Open-Meteo — PM2.5 model CAMS per kab/kota (pembanding validasi, tidak ikut skor)"
    sumber_data = "open_meteo_cams"
    tingkat = "kabupaten (stasiun virtual)"
    resolusi = "jam -> mingguan (WIB)"
    grid = GRID_CAMS
    variabel = 1
    url = URL_CAMS

    def _awal(self):
        return max(CAMS_AWAL, date.fromisoformat(getattr(settings, "OPEN_METEO_AWAL", "2025-01-01")))

    def tarik(self, ambil):
        sumber = SumberData.objects.get(pk=self.sumber_data)
        wil = self._wilayah()
        stasiun = {}
        for w in wil:
            st, _ = StasiunUdara.objects.get_or_create(
                sumber=sumber, id_sumber=w.kode,
                defaults={"nama": f"CAMS {w.nama}", "penyedia": "Open-Meteo / CAMS (model)", "lat": w.titik_lat,
                          "lon": w.titik_lon, "wilayah": w})
            stasiun[w.kode] = st
        terakhir = {}
        for k, t, m in UdaraMingguan.objects.filter(stasiun__sumber=sumber, parameter="pm25").values_list(
                "stasiun__id_sumber", "tahun", "minggu"):
            if (t, m) > terakhir.get(k, (0, 0)):
                terakhir[k] = (t, m)
        batches, akhir = self._batch(wil, terakhir)
        self.detail.update({"kab": len(wil), "sel_grid": sum(len(d) for _, d in batches)})

        def simpan(b, blok, akhir):
            lengkap = minggu_lengkap(b[0], akhir)
            for (sel, anggota), isi in zip(b[1], blok):
                try:
                    agg = agregat_mingguan(pengukuran_cams(isi), lengkap)
                except (ValueError, TypeError) as e:
                    self.peringatan(f"sel {sel}: {e}")
                    continue
                for w in anggota:
                    st = stasiun[w.kode]
                    for (t, m), a in agg.items():
                        UdaraMingguan.objects.update_or_create(
                            stasiun=st, tahun=t, minggu=m, parameter="pm25",
                            defaults={"rerata": round(a["rerata"], 2), "maks": round(a["maks"], 2),
                                      "n_hari": a["n_hari"], "n_jam": a["n_jam"]})
                        self.periode(f"{t}-W{m:02d}")
                    self.baris += len(agg)
                    if agg:
                        ujung = max(date.fromisocalendar(t, m, 7) for t, m in agg)
                        if not st.data_terakhir or ujung > st.data_terakhir:
                            st.data_terakhir = ujung
                            st.save(update_fields=["data_terakhir"])

        self._jalankan_batch(ambil, batches, akhir, {"hourly": "pm2_5", "domains": "cams_global"}, simpan)
