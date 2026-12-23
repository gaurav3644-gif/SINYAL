"""Konektor data PUBLIK asli (bukan sintetis). Lihat README bagian 'Data publik'."""
from .chirps import Chirps
from .dhis2 import LISENSI_DHIS2, Dhis2
from .firms import Firms
from .nasa_power import NasaPower
from .open_meteo import OpenMeteoCAMS, OpenMeteoERA5
from .openaq import OpenAQ
from .pkh import SitrepPKH
from .sentinel import SentinelPKM, SentinelRS
from .skdr_pdf import SkdrPdf
from .who import FluID, FluNet
from .worldpop import WorldPop

KONEKTOR = {k.kode: k for k in (FluID, FluNet, SentinelPKM, SentinelRS, SitrepPKH, Chirps, NasaPower, SkdrPdf, OpenAQ, OpenMeteoERA5, OpenMeteoCAMS, WorldPop, Firms, Dhis2)}

# SumberData untuk data publik (tidak muncul di pilihan unggah template)
SUMBER_PUBLIK = {
    "who_fluid": {"nama": "WHO FluID (ILI/SARI nasional)", "pemilik": "WHO / Kemenkes", "lapisan": "manusia"},
    "who_flunet": {"nama": "WHO FluNet (virologi nasional)", "pemilik": "WHO / Kemenkes (NIC)", "lapisan": "manusia"},
    "skdr_pdf": {"nama": "SKDR laporan mingguan PDF (provinsi)", "pemilik": "Kemenkes PHEOC", "lapisan": "manusia"},
    "openaq_pm25": {"nama": "OpenAQ PM2.5 stasiun (pembanding validasi)", "pemilik": "OpenAQ / penyedia stasiun (publik)",
                    "lapisan": "lingkungan"},
    "open_meteo_era5": {"nama": "Open-Meteo ERA5 (suhu, kelembapan, hujan; tidak ikut skor)", "pemilik": "Open-Meteo / ECMWF Copernicus (CC BY 4.0)",
                        "lapisan": "lingkungan"},
    "open_meteo_cams": {"nama": "Open-Meteo CAMS PM2.5 model (pembanding validasi)", "pemilik": "Open-Meteo / Copernicus CAMS (CC BY 4.0)",
                        "lapisan": "lingkungan"},
    "sentinel_pkm": {"nama": "Sentinel ILI Puskesmas (Surveilans ILI-SARI)", "pemilik": "Kemenkes (situs ILI-SARI)",
                     "lapisan": "manusia"},
    "sentinel_rs": {"nama": "Sentinel SARI rumah sakit (Surveilans ILI-SARI)", "pemilik": "Kemenkes (situs ILI-SARI)",
                    "lapisan": "manusia"},
    "pkh_sitrep": {"nama": "Sitrep Ditjen PKH (iSIKHNAS)", "pemilik": "Kementan Ditjen PKH", "lapisan": "hewan"},
    "nasa_power": {"nama": "NASA POWER (suhu & kelembapan)", "pemilik": "NASA LaRC (publik)", "lapisan": "lingkungan"},
    "chirps_v3": {"nama": "CHIRPS v3.0 (curah hujan satelit, konektor)", "pemilik": "UCSB Climate Hazards Center (publik)",
                  "lapisan": "lingkungan"},
    "worldpop_ppp": {"nama": "WorldPop penduduk 2020 (penyebut; tidak ikut skor)", "pemilik": "WorldPop, University of Southampton (CC BY 4.0)",
                     "lapisan": "manusia"},
    "firms_viirs": {"nama": "NASA FIRMS titik panas VIIRS (konteks; tidak ikut skor)", "pemilik": "NASA LANCE / FIRMS (data terbuka, kunci gratis)",
                    "lapisan": "lingkungan"},
    "bps_penduduk": {"nama": "BPS: penduduk per kab/kota (tabel unduhan)", "pemilik": "Badan Pusat Statistik (bps.go.id)", "lapisan": "manusia"},
    # data dari SISTEM LAIN (DHIS2); bukan data publik, ikuti perjanjian data dengan pengelolanya
    "dhis2_manusia": {"nama": "DHIS2: data manusia (ILI/SARI/spesimen)", "pemilik": "Pengelola instansi DHIS2 (sesuai perjanjian data)",
                      "lapisan": "manusia"},
    "dhis2_hewan": {"nama": "DHIS2: data hewan", "pemilik": "Pengelola instansi DHIS2 (sesuai perjanjian data)", "lapisan": "hewan"},
    "dhis2_lingkungan": {"nama": "DHIS2: data lingkungan", "pemilik": "Pengelola instansi DHIS2 (sesuai perjanjian data)",
                         "lapisan": "lingkungan"},
}
# Status izin penggunaan data awal (selain ini 'belum jelas' sampai dikonfirmasi pemiliknya)
IZIN_AWAL = {
    "worldpop_ppp": ("lisensi_terbuka", "CC BY 4.0"), "open_meteo_era5": ("lisensi_terbuka", "CC BY 4.0"),
    "open_meteo_cams": ("lisensi_terbuka", "CC BY 4.0"), "nasa_power": ("lisensi_terbuka", "data NASA terbuka"),
    "chirps_v3": ("lisensi_terbuka", "data terbuka UCSB CHC"), "firms_viirs": ("lisensi_terbuka", "data terbuka NASA FIRMS (wajib pengakuan)"),
    "dhis2_manusia": ("perjanjian_diperlukan", "data milik pengelola instansi DHIS2"),
    "dhis2_hewan": ("perjanjian_diperlukan", "data milik pengelola instansi DHIS2"),
    "dhis2_lingkungan": ("perjanjian_diperlukan", "data milik pengelola instansi DHIS2"),
    "sentinel_pkm": ("belum_jelas", "halaman sumber tidak mencantumkan syarat pakai; mohon izin tertulis pengelola"),
    "sentinel_rs": ("belum_jelas", "halaman sumber tidak mencantumkan syarat pakai; mohon izin tertulis pengelola"),
}

# kode sumber data -> kode konektor yang mengisinya (bila berbeda)
KONEKTOR_DARI_SUMBER = {"chirps_v3": "chirps"}

LISENSI = {k.sumber_data: k.lisensi for k in KONEKTOR.values()}
LISENSI.update({"dhis2_hewan": LISENSI_DHIS2, "dhis2_lingkungan": LISENSI_DHIS2})


def catatan_lisensi(kode_sumber):
    return LISENSI.get(kode_sumber, "")
