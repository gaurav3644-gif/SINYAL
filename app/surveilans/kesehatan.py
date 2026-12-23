"""Kesehatan konektor: apakah tiap sumber data terisi tepat waktu, atau sudah basi, tertunda, atau gagal berulang.

Tingkat: "baik" (hijau), "catatan" (kuning: sebagian berhasil, belum pernah ditarik, belum dikonfigurasi), "perhatian" (merah:
gagal berulang, sudah lama tidak ditarik, data tertinggal).
Ambang di AMBANG ditetapkan dari keterlambatan terbit yang lazim ditambah kelonggaran; sesuaikan bila sumbernya berubah.
Hanya 'perhatian' yang memunculkan spanduk di semua halaman.
"""
import re
from datetime import date, timedelta

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from .models import TarikanData

GAGAL_BERULANG = 3          # tarikan gagal berturut-turut

# kode konektor -> (maks hari sejak tarikan sukses terakhir; maks minggu data tertinggal). None = tidak diperiksa.
# Sumber mingguan dijadwalkan tiap Senin, jadi 9 hari = seminggu ditambah dua hari kelonggaran.
AMBANG = {
    "who_fluid": (9, 8), "who_flunet": (9, 8), "skdr_pdf": (9, 8),
    "sentinel_pkm": (9, 4), "sentinel_rs": (9, 4),
    "pkh_sitrep": (9, 12),                       # bulanan: laporan terbit dengan jeda 1-2 bulan
    "nasa_power": (9, 5), "chirps": (9, 8), "open_meteo_era5": (9, 5), "open_meteo_cams": (9, 4), "openaq_pm25": (9, None),
    "firms": (9, 3),
    "worldpop": (None, None),                    # statis (setahun sekali)
    "dhis2": (9, 4),
}


def _aktif(kode):
    """(aktif, alasan bila tidak). Konektor yang butuh kunci/alamat dan belum diisi bukan 'rusak', hanya tidak aktif."""
    if kode == "firms" and not getattr(settings, "FIRMS_MAP_KEY", ""):
        return False, "kunci NASA FIRMS (FIRMS_MAP_KEY) belum diisi"
    if kode == "dhis2" and not (getattr(settings, "DHIS2_URL", "") and getattr(settings, "DHIS2_TOKEN", "")):
        return False, "DHIS2_URL atau DHIS2_TOKEN belum diisi"
    return True, ""


def lag_data(label, hari_ini):
    """Minggu data tertinggal dari 'YYYY-Www' atau 'YYYY-MM'; None bila bentuknya lain (mis. tahun saja)."""
    m = re.match(r"^(\d{4})-W(\d{1,2})$", label or "")
    if m:
        try:
            akhir = date.fromisocalendar(int(m.group(1)), int(m.group(2)), 7)
        except ValueError:
            return None
        return max(0, (hari_ini - akhir).days // 7)
    m = re.match(r"^(\d{4})-(\d{2})$", label or "")
    if m:
        t, b = int(m.group(1)), int(m.group(2))
        if not 1 <= b <= 12:
            return None
        akhir = date(t + (b == 12), b % 12 + 1, 1) - timedelta(days=1)
        return max(0, (hari_ini - akhir).days // 7)
    return None


def kesehatan_konektor(kode, sekarang=None):
    sekarang = sekarang or timezone.now()
    from .konektor import KONEKTOR
    k = KONEKTOR[kode]
    hasil = {"kode": kode, "nama": k.nama, "status": "", "tingkat": "baik", "alasan": [], "terakhir_sukses": None, "hari": None,
             "data_akhir": "", "lag_minggu": None, "gagal_beruntun": 0}
    aktif, sebab = _aktif(kode)
    if not aktif:
        return {**hasil, "status": "tidak aktif", "tingkat": "catatan", "alasan": [sebab]}
    riwayat = list(TarikanData.objects.filter(konektor=kode).exclude(status="berjalan").order_by("-mulai")[:6])
    if not riwayat:
        return {**hasil, "status": "belum pernah", "tingkat": "catatan", "alasan": ["belum pernah ditarik"]}
    for t in riwayat:
        if t.status != "gagal":
            break
        hasil["gagal_beruntun"] += 1
    sukses = next((t for t in riwayat if t.status in ("berhasil", "sebagian")), None)
    maks_hari, maks_lag = AMBANG.get(kode, (9, None))
    perhatian = []
    if hasil["gagal_beruntun"] >= GAGAL_BERULANG:
        perhatian.append(f"gagal {hasil['gagal_beruntun']} kali berturut-turut")
    if sukses is None:
        perhatian.append("belum ada tarikan yang berhasil")
    else:
        hasil["terakhir_sukses"] = sukses.selesai or sukses.mulai
        hasil["hari"] = (sekarang - hasil["terakhir_sukses"]).days
        hasil["data_akhir"] = sukses.data_akhir
        if maks_hari is not None and hasil["hari"] > maks_hari:
            perhatian.append(f"terakhir berhasil {hasil['hari']} hari lalu (batas {maks_hari} hari)")
        lag = lag_data(sukses.data_akhir, sekarang.date())
        hasil["lag_minggu"] = lag
        if maks_lag is not None and lag is not None and lag > maks_lag:
            perhatian.append(f"data baru sampai {sukses.data_akhir}, tertinggal {lag} minggu (batas {maks_lag})")
    catatan = []
    if riwayat[0].status == "sebagian":
        catatan.append("tarikan terakhir berhasil sebagian (lihat pesan)")
    if riwayat[0].status == "gagal" and not perhatian:
        catatan.append("tarikan terakhir gagal (belum berulang)")
    if perhatian:
        return {**hasil, "status": "perlu perhatian", "tingkat": "perhatian", "alasan": perhatian + catatan}
    if catatan:
        return {**hasil, "status": "dengan catatan", "tingkat": "catatan", "alasan": catatan}
    return {**hasil, "status": "sehat", "alasan": []}


def kesehatan_semua(sekarang=None):
    from .management.commands.tarik_data_publik import URUTAN
    return [kesehatan_konektor(k, sekarang) for k in URUTAN]


def ringkas(daftar):
    return {"perhatian": [d for d in daftar if d["tingkat"] == "perhatian"], "catatan": [d for d in daftar if d["tingkat"] == "catatan"],
            "baik": [d for d in daftar if d["tingkat"] == "baik"]}


def spanduk(detik_cache=300):
    """Daftar sumber 'perlu perhatian' untuk spanduk (di-cache beberapa menit). Kosong pada basis data sintetis."""
    if getattr(settings, "DB_PERAN", "") == "sintetis":
        return []
    nilai = cache.get("kesehatan_spanduk")
    if nilai is None:
        nilai = [{"nama": d["nama"].split(" — ")[0].split(" (")[0].strip(), "alasan": "; ".join(d["alasan"])}
                 for d in ringkas(kesehatan_semua())["perhatian"]]
        cache.set("kesehatan_spanduk", nilai, detik_cache)
    return nilai
