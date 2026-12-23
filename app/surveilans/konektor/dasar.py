"""Kerangka konektor data publik: pengambilan sopan, arsip asli ber-SHA-256, log tarikan, audit.

Prinsip:
- User-Agent mengidentifikasi proyek + kontak (settings.KONEKTOR_USER_AGENT).
- Jeda minimum per host (settings.KONEKTOR_JEDA_DETIK), percobaan ulang dengan backoff untuk 429/5xx/timeout.
- Setiap respons yang dipakai disimpan apa adanya di MEDIA_ROOT/arsip_publik/<konektor>/<sha256>.<ext>
  dan dicatat di ArsipSumber (URL, SHA-256, ukuran, waktu). Mode --offline memakai arsip terakhir per URL.
- Kegagalan satu konektor TIDAK menghentikan konektor lain (ditangkap di jalankan()).
"""
import hashlib
import os
import socket
import logging
import threading
import time
import traceback
from pathlib import Path
from urllib.parse import urlparse

import requests
from django.conf import settings
from django.utils import timezone

from ..audit import catat
from ..models import ArsipSumber, TarikanData

log = logging.getLogger(__name__)


class GagalAmbil(Exception):
    pass


class TidakAda(GagalAmbil):
    """404 / halaman belum terbit: bukan galat konektor."""


def _ext(url, tipe):
    p = urlparse(url).path.lower()
    for e in (".csv", ".pdf", ".html", ".json", ".tif", ".gz", ".cog"):
        if p.endswith(e):
            return e
    if "json" in (tipe or ""):
        return ".json"
    if "csv" in (tipe or "") or "format=csv" in url.lower():
        return ".csv"
    return ".bin"


class Pengambil:
    _kunci = threading.Lock()
    _terakhir = {}  # host -> waktu permintaan terakhir

    def __init__(self, konektor, tarikan=None, offline=False, simpan_arsip=True):
        self.konektor = konektor
        self.tarikan = tarikan
        self.offline = offline
        self.simpan_arsip = simpan_arsip
        self.unduhan = 0
        self.dari_cache = 0
        self.sesi = requests.Session()
        self.sesi.headers["User-Agent"] = settings.KONEKTOR_USER_AGENT
        self.jeda = settings.KONEKTOR_JEDA_DETIK
        self.akar = Path(settings.MEDIA_ROOT) / "arsip_publik" / konektor

    def _tunggu(self, host):
        with self._kunci:
            sisa = self._terakhir.get(host, 0) + self.jeda - time.monotonic()
            if sisa > 0:
                time.sleep(sisa)
            self._terakhir[host] = time.monotonic()

    def arsip_terakhir(self, url):
        a = ArsipSumber.objects.filter(url=url).order_by("-diambil").first()
        if a and Path(a.path).exists():
            return a
        return None

    def ambil(self, url, params=None, timeout=60, coba=4, pakai_cache=False, arsipkan=None):
        """Kembalikan (bytes, ArsipSumber|None). pakai_cache=True: pakai arsip bila ada (data historis tak berubah)."""
        kunci_url = url if not params else requests.Request("GET", url, params=params).prepare().url
        if self.offline or pakai_cache:
            a = self.arsip_terakhir(kunci_url)
            if a:
                self.dari_cache += 1
                return Path(a.path).read_bytes(), a
            if self.offline:
                raise GagalAmbil(f"Mode offline: belum ada arsip untuk {kunci_url}")
        host = urlparse(url).netloc
        galat = None
        for i in range(coba):
            self._tunggu(host)
            try:
                r = self.sesi.get(url, params=params, timeout=timeout)
            except requests.RequestException as e:
                galat = f"{type(e).__name__}: {e}"
            else:
                if r.status_code == 404:
                    raise TidakAda(f"404 {kunci_url}")
                if r.status_code == 200:
                    self.unduhan += 1
                    isi = r.content
                    a = None
                    if self.simpan_arsip if arsipkan is None else arsipkan:
                        a = self._arsipkan(kunci_url, isi, r.headers.get("Content-Type", ""))
                    return isi, a
                galat = f"HTTP {r.status_code}"
                if r.status_code not in (429, 500, 502, 503, 504):
                    break
            time.sleep(min(60, 3 * 2 ** i))
        raise GagalAmbil(f"{galat} setelah {coba} percobaan: {kunci_url}")

    def _arsipkan(self, url, isi, tipe):
        h = hashlib.sha256(isi).hexdigest()
        self.akar.mkdir(parents=True, exist_ok=True)
        p = self.akar / f"{h}{_ext(url, tipe)}"
        if not p.exists():
            p.write_bytes(isi)
            p.chmod(0o640)
        a = ArsipSumber.objects.filter(url=url, sha256=h).first()
        if a is None:
            a = ArsipSumber.objects.create(konektor=self.konektor, url=url[:500], sha256=h, path=str(p),
                                           ukuran=len(isi), tipe=tipe[:100], tarikan=self.tarikan)
        return a


class Konektor:
    """Turunan wajib mengisi kode, nama, lapisan, tingkat, lisensi, dan tarik(ctx)."""

    kode = ""
    nama = ""
    sumber_data = ""          # kode SumberData
    tingkat = ""              # nasional / provinsi / kabupaten
    resolusi = ""             # mingguan / bulanan / harian->mingguan
    url_info = ""
    lisensi = ""
    eksperimental = False

    def __init__(self, offline=False, sejak=None, pemicu="perintah", pengguna=None, opsi=None):
        self.offline = offline
        self.sejak = sejak            # (tahun, minggu) atau None
        self.pemicu = pemicu
        self.pengguna = pengguna
        self.opsi = opsi or {}
        self.galat = []
        self.baris = 0
        self.data_awal = None
        self.data_akhir = None
        self.detail = {}

    def peringatan(self, pesan):
        log.warning("[%s] %s", self.kode, pesan)
        if len(self.galat) < 200:
            self.galat.append(str(pesan)[:500])

    def validasi(self, objek):
        """Saring baris lewat aturan yang sama dengan unggahan CSV (surveilans.validasi.saring_konektor).
        Baris ditolak tidak disimpan; jumlahnya tercatat di detail tarikan ('validasi')."""
        from ..validasi import saring_konektor
        ok, r = saring_konektor(objek)
        v = self.detail.setdefault("validasi", {"diperiksa": 0, "ditolak": 0, "peringatan": 0, "contoh": []})
        v["diperiksa"] += len(objek)
        v["ditolak"] += r["ditolak"]
        v["peringatan"] += r["peringatan"]
        for c in r["contoh"]:
            if len(v["contoh"]) < 20:
                v["contoh"].append(c)
            if c.startswith("DITOLAK"):
                self.peringatan(c)
        return ok

    def periode(self, label):
        if label:
            if self.data_awal is None or label < self.data_awal:
                self.data_awal = label
            if self.data_akhir is None or label > self.data_akhir:
                self.data_akhir = label

    butuh = ()   # modul Python opsional yang diperlukan (requirements-konektor.txt)

    def dependensi_kurang(self):
        import importlib.util
        return [m for m in self.butuh if importlib.util.find_spec(m) is None]

    def tarik(self, ambil):  # pragma: no cover - diimplementasikan turunan
        raise NotImplementedError

    def jalankan(self, tarikan=None):
        t = tarikan or TarikanData.objects.create(konektor=self.kode, pemicu=self.pemicu,
                                                  sejak=(f"{self.sejak[0]}-W{self.sejak[1]:02d}" if self.sejak else ""))
        t.detail = {**(t.detail or {}), "pid": os.getpid(), "host": socket.gethostname()}
        t.save(update_fields=["detail"])
        ambil = Pengambil(self.kode, tarikan=t, offline=self.offline)
        status = "berhasil"
        try:
            kurang = self.dependensi_kurang()
            if kurang:
                raise RuntimeError(f"Dependensi opsional belum terpasang: {', '.join(kurang)}. Jalankan: "
                                   "pip install -r requirements-konektor.txt (konektor lain tetap berjalan).")
            self.tarik(ambil)
            if self.galat:
                status = "sebagian"
        except Exception as e:  # konektor lain tetap jalan
            status = "gagal"
            self.galat.append(f"{type(e).__name__}: {e}"[:500])
            self.detail["traceback"] = traceback.format_exc()[-3000:]
            log.exception("Konektor %s gagal", self.kode)
        t.status = status
        t.selesai = timezone.now()
        t.baris = self.baris
        t.unduhan = ambil.unduhan
        t.dari_cache = ambil.dari_cache
        t.data_awal = self.data_awal or ""
        t.data_akhir = self.data_akhir or ""
        t.galat = self.galat
        t.detail = {**self.detail, "pid": os.getpid()}
        t.save()
        catat(None, "tarik_data_publik", f"{self.kode} #{t.pk}", {
            "status": status, "baris": self.baris, "unduhan": ambil.unduhan, "dari_cache": ambil.dari_cache,
            "data": [t.data_awal, t.data_akhir], "galat": self.galat[:5], "pemicu": self.pemicu,
            "pengguna": getattr(self.pengguna, "username", None)}, pengguna=self.pengguna)
        return t


def _hidup(pid):
    """Apakah proses pid masih berjalan? (Windows: JANGAN os.kill(pid, 0) — itu menghentikan prosesnya.)"""
    try:
        pid = int(pid)
    except (ValueError, TypeError):
        return False
    if os.name == "nt":
        import ctypes
        PROCESS_QUERY_LIMITED_INFORMATION, STILL_ACTIVE = 0x1000, 259
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            kode = ctypes.c_ulong()
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(kode))) and kode.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def bersihkan_tarikan_basi(jam=12):
    """Tandai tarikan 'berjalan' yang prosesnya sudah mati (dimatikan/crash) sebagai gagal.
    Tarikan dapat diulang kapan saja: data disimpan dengan upsert/ganti-per-periode dan berkas yang
    sudah diarsipkan dipakai ulang, jadi menjalankan ulang melanjutkan dari titik terakhir."""
    from django.utils import timezone
    n = 0
    batas = timezone.now() - __import__("datetime").timedelta(hours=jam)
    host = socket.gethostname()
    for t in TarikanData.objects.filter(status="berjalan"):
        d = t.detail or {}
        pid = d.get("pid")
        basi = (pid and d.get("host") == host and not _hidup(pid)) or t.mulai < batas or \
            (not pid and t.mulai < timezone.now() - __import__("datetime").timedelta(minutes=10))
        if basi:
            t.status = "gagal"
            t.selesai = timezone.now()
            t.galat = list(t.galat or []) + ["Proses terhenti sebelum selesai (dimatikan/terputus). Jalankan ulang: "
                                             "data yang sudah tersimpan tetap dan arsip dipakai ulang."]
            t.save()
            n += 1
    return n
