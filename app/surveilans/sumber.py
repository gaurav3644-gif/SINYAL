"""Spesifikasi sumber data & pemetaan kolom ekspor -> kolom kanonik.

Nama kolom per sumber di bawah adalah ASUMSI untuk prototipe. Saat ekspor asli
dari tiap sistem diperoleh, cukup sesuaikan alias di sini; dashboard tidak berubah.
"""
from .models import LAPISAN_HEWAN, LAPISAN_LINGKUNGAN, LAPISAN_MANUSIA

# Kolom kunci yang sama untuk semua sumber
KUNCI = [
    ("kode_wilayah", ["kode_wilayah", "kode_kabkota", "kode_kab", "kd_kab", "kode_kemendagri"]),
    ("tahun", ["tahun", "year", "thn"]),
    ("minggu", ["minggu", "minggu_epid", "minggu_ke", "epi_week", "week"]),
]

# kanonik, alias, wajib
SUMBER = {
    "sentinel_ili_sari": {
        "nama": "Sentinel ILI/SARI (Kemenkes)",
        "pemilik": "Kemenkes",
        "lapisan": LAPISAN_MANUSIA,
        "kolom": [
            ("jumlah_ili", ["jumlah_ili", "ili"], False),
            ("jumlah_sari", ["jumlah_sari", "sari"], False),
            ("spesimen_diperiksa", ["spesimen_diperiksa", "spesimen"], False),
            ("influenza_positif", ["influenza_positif", "flu_positif"], False),
        ],
    },
    "skdr": {
        "nama": "SKDR (Kemenkes)",
        "pemilik": "Kemenkes",
        "lapisan": LAPISAN_MANUSIA,
        "kolom": [
            ("jumlah_ili", ["kasus_ili", "jumlah_ili", "ili"], True),
        ],
    },
    "size": {
        "nama": "SIZE - Sistem Informasi Zoonosis & EID",
        "pemilik": "Kemenkes/Kementan/KLHK",
        "lapisan": LAPISAN_MANUSIA,
        "kolom": [
            ("jumlah_sari", ["suspek_zoonosis_pernapasan", "jumlah_sari"], True),
            ("spesimen_diperiksa", ["spesimen_diperiksa"], False),
            ("influenza_positif", ["lab_positif", "influenza_positif"], False),
        ],
    },
    "isikhnas": {
        "nama": "iSIKHNAS (Kementan)",
        "pemilik": "Kementan",
        "lapisan": LAPISAN_HEWAN,
        "kolom": [
            ("spesies", ["spesies", "jenis_hewan"], True),
            ("jumlah_sakit", ["jumlah_sakit", "sakit"], False),
            ("jumlah_mati_mendadak", ["jumlah_mati_mendadak", "mati_mendadak", "mati"], False),
            ("sampel_diperiksa", ["sampel_diperiksa", "sampel"], False),
            ("lab_positif", ["lab_positif", "positif"], False),
        ],
    },
    "sehatsatli": {
        "nama": "SEHATSATLI (satwa liar, KLHK)",
        "pemilik": "KLHK",
        "lapisan": LAPISAN_HEWAN,
        "kolom": [
            ("spesies", ["spesies", "kelompok_satwa"], True),
            ("jumlah_sakit", ["jumlah_sakit", "sakit"], False),
            ("jumlah_mati_mendadak", ["jumlah_mati_mendadak", "mati"], False),
            ("sampel_diperiksa", ["sampel_diperiksa"], False),
            ("lab_positif", ["lab_positif"], False),
        ],
    },
    "chirps": {
        "nama": "CHIRPS (curah hujan satelit, unggahan CSV)",
        "pemilik": "UCSB CHC (publik)",
        "lapisan": LAPISAN_LINGKUNGAN,
        "kolom": [("curah_hujan_mm", ["curah_hujan_mm", "precip_mm", "hujan_mm"], True)],
    },
    "era5": {
        "nama": "ERA5 (suhu reanalisis)",
        "pemilik": "Copernicus/ECMWF (publik)",
        "lapisan": LAPISAN_LINGKUNGAN,
        "kolom": [("suhu_rata_c", ["suhu_rata_c", "t2m_mean_c", "suhu"], True)],
    },
    "bmkg": {
        "nama": "BMKG (stasiun)",
        "pemilik": "BMKG",
        "lapisan": LAPISAN_LINGKUNGAN,
        "kolom": [
            ("curah_hujan_mm", ["curah_hujan_mm", "rr"], False),
            ("suhu_rata_c", ["suhu_rata_c", "tavg"], False),
        ],
    },
}

SPESIES_ALIAS = {
    "unggas": "unggas", "ayam": "unggas", "itik": "unggas", "bebek": "unggas", "entog": "unggas", "burung": "unggas",
    "babi": "babi",
    "satwa_liar": "satwa_liar", "satwa liar": "satwa_liar", "kelelawar": "satwa_liar", "primata": "satwa_liar",
    "lainnya": "lainnya",
}

FLOAT_FIELDS = {"curah_hujan_mm", "suhu_rata_c"}

# Kolom contoh untuk template CSV (urutan kolom header)
def header_template(kode):
    spec = SUMBER[kode]
    kunci = {"skdr": ["kode_kab", "tahun", "minggu_epid"]}.get(kode, ["kode_wilayah", "tahun", "minggu"])
    return kunci + [alias[0] for _, alias, _ in spec["kolom"]]


def pastikan_sumber():
    from .models import SumberData

    from .konektor import IZIN_AWAL, SUMBER_PUBLIK

    for kode, s in list(SUMBER.items()) + list(SUMBER_PUBLIK.items()):
        obj, _ = SumberData.objects.update_or_create(
            kode=kode, defaults={"nama": s["nama"], "lapisan": s["lapisan"], "pemilik": s["pemilik"]}
        )
        if obj.status_izin == "belum_jelas" and kode in IZIN_AWAL:   # jangan menimpa status yang sudah dikonfirmasi pengelola
            obj.status_izin, obj.catatan_izin = IZIN_AWAL[kode]
            obj.save(update_fields=["status_izin", "catatan_izin"])
