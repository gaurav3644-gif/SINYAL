"""Pengaturan Django — SINYAL ILI/SARI (prototipe).

Semua nilai sensitif dibaca dari environment variable (lihat .env.example).
Tanpa DB_ENGINE=postgres, aplikasi memakai SQLite (mode demo lokal).
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

BASE_DIR = Path(__file__).resolve().parent.parent


def _muat_env_lokal(berkas):
    """Pemakaian lokal (tanpa Docker): baca KUNCI=NILAI dari berkas .env di folder proyek bila ada.
    Tidak menimpa variabel lingkungan yang sudah diatur (Docker env_file tetap menang). .env sudah di .gitignore."""
    try:
        teks = berkas.read_text(encoding="utf-8")
    except OSError:
        return
    for baris in teks.splitlines():
        baris = baris.strip()
        if not baris or baris.startswith("#") or "=" not in baris:
            continue
        kunci, _, nilai = baris.partition("=")
        os.environ.setdefault(kunci.strip(), nilai.strip().strip('"').strip("'"))


_muat_env_lokal(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "ya")


DEBUG = env_bool("DJANGO_DEBUG", True)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or (
    "demo-only-insecure-key-ganti-di-produksi" if DEBUG else None
)
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY wajib diisi bila DJANGO_DEBUG=false")

ALLOWED_HOSTS = [host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if host.strip()]
# Railway supplies the public hostname to the one-service deployment. Explicit
# DJANGO_ALLOWED_HOSTS entries still work for custom domains.
railway_host = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
if railway_host and railway_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(railway_host)
USE_X_FORWARDED_HOST = not DEBUG  # Next.js proxies public requests to the private Django service.
CSRF_TRUSTED_ORIGINS = [o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o]
if railway_host:
    CSRF_TRUSTED_ORIGINS.append(f"https://{railway_host}")
if DEBUG:
    CSRF_TRUSTED_ORIGINS.extend(["http://localhost:3000", "http://127.0.0.1:3000"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "rest_framework",
    "surveilans",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "surveilans.language.SiteLanguageMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "surveilans.pemakaian.PemakaianMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "surveilans.context.kesehatan",
                "django.contrib.messages.context_processors.messages",
                "surveilans.context.peran",
                "surveilans.context.basemap",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

database_url = os.environ.get("DATABASE_URL", "").strip()
if database_url or os.environ.get("DB_ENGINE", "sqlite") == "postgres":
    parsed_database = urlparse(database_url) if database_url else None
    if parsed_database and parsed_database.scheme not in ("postgres", "postgresql"):
        raise RuntimeError("DATABASE_URL harus memakai skema postgres atau postgresql")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": unquote(parsed_database.path.lstrip("/")) if parsed_database else os.environ.get("POSTGRES_DB", "onehealth"),
            "USER": unquote(parsed_database.username or "") if parsed_database else os.environ.get("POSTGRES_USER", "onehealth"),
            "PASSWORD": unquote(parsed_database.password or "") if parsed_database else os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": parsed_database.hostname if parsed_database else os.environ.get("POSTGRES_HOST", "db"),
            "PORT": parsed_database.port or "5432" if parsed_database else os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    # Demo lokal: SQLite. Data NYATA dan data CONTOH disimpan di FILE TERPISAH agar tidak bercampur:
    #   DATA_NYATA_publik.sqlite3        <- JALANKAN_DASHBOARD.bat / PERBARUI_DATA.bat (data publik asli)
    #   DATA_CONTOH_SINTETIS_demo.sqlite3 <- bawaan bila SQLITE_PATH kosong (demo, data sintetis)
    # SQLITE_PATH memilih file lain.
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": Path(os.environ.get("SQLITE_PATH") or BASE_DIR / "DATA_CONTOH_SINTETIS_demo.sqlite3"),
            "OPTIONS": {"timeout": 60, "transaction_mode": "IMMEDIATE", "init_command": "PRAGMA journal_mode=WAL;"},
        }
    }

# Peran basis data: "nyata" (hanya data asli; buat_data_contoh ditolak), "sintetis" (hanya data contoh; konektor
# publik ditolak), atau "gabungan" (keduanya, dipisah oleh mode Publik asli | Sintetis | Gabungan; bawaan server).
# Bila DB_PERAN kosong: ditebak dari nama file SQLite (…NYATA… / …SINTETIS…), selain itu "gabungan".
def _tebak_peran_db():
    if os.environ.get("DB_PERAN"):
        return os.environ["DB_PERAN"].strip().lower()
    nama = str(DATABASES["default"]["NAME"]).upper()
    if DATABASES["default"]["ENGINE"].endswith("sqlite3"):
        if "NYATA" in nama:
            return "nyata"
        if "SINTETIS" in nama:
            return "sintetis"
    return "gabungan"


DB_PERAN = _tebak_peran_db()
# Uji otomatis memakai basis data uji tersendiri: peran "gabungan" agar uji data contoh & konektor sama-sama jalan
# walau SQLITE_PATH sedang menunjuk ke DATA_NYATA_… (mis. dijalankan dari jendela .bat).
if len(sys.argv) > 1 and sys.argv[1] == "test":
    DB_PERAN = "gabungan"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "id"
TIME_ZONE = "Asia/Jakarta"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "setelah_masuk"
LOGOUT_REDIRECT_URL = "login"

# Batas unggahan: file CSV agregat kecil saja.
DATA_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_BYTES_BEBAS = 10 * 1024 * 1024
# File asli unggahan disimpan PRIVAT: tidak ada MEDIA_URL yang disajikan web server.
MEDIA_ROOT = Path(os.environ.get("DJANGO_MEDIA_ROOT", BASE_DIR / "media_privat"))
FILE_UPLOAD_PERMISSIONS = 0o640

# Sesi & keamanan
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_COOKIE_HTTPONLY = True
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
# strict-origin-when-cross-origin: permintaan ubin peta ke penyedia lain tetap membawa Referer (asal saja, tanpa
# path/query). "same-origin"/"no-referrer" membuat penyedia ubin (mis. OSM) memblokir: "403 Access blocked".
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# Peta dasar (basemap) Leaflet — dapat diatur lewat .env.
# * JANGAN pakai tile.openstreetmap.org untuk aplikasi (kebijakan ubin OSM: "403 Access blocked", osm.wiki/Blocked).
# * CARTO raster (light_all/Positron) sejak 25-09-2026 WAJIB kunci API gratis (carto.com/basemaps/apikey; non-komersial
#   s.d. 5 juta permintaan/bulan). Tanpa kunci CARTO mengirim ubin "API KEY REQUIRED" (HTTP 200, tidak terdeteksi sebagai
#   galat). Isi CARTO_API_KEY untuk memakainya.
# * Bawaan tanpa kunci: Esri World Light Gray Base (diuji 22-10-2026: HTTP 200, ubin asli).
# * BASEMAP_AKTIF=0 mematikan peta dasar (intranet/luring): hanya batas wilayah di latar polos.
CARTO_API_KEY = os.environ.get("CARTO_API_KEY", "").strip()
if CARTO_API_KEY:
    _BM_URL = f"https://basemaps.cartocdn.com/rastertiles/light_all/{{z}}/{{x}}/{{y}}.png?key={CARTO_API_KEY}"
    _BM_ATR = ('© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors '
               '© <a href="https://carto.com/attributions">CARTO</a>')
else:
    _BM_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
    _BM_ATR = "Tiles © <a href=\"https://www.esri.com\">Esri</a> — Esri, HERE, Garmin, © OpenStreetMap contributors, GIS user community"
BASEMAP_URL = os.environ.get("BASEMAP_URL", _BM_URL)
BASEMAP_ATTRIBUTION = os.environ.get("BASEMAP_ATTRIBUTION", _BM_ATR)
BASEMAP_AKTIF = os.environ.get("BASEMAP_AKTIF", "1") != "0"
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}

LOGGING = {
    "version": 1,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}


# ---------------------------------------------------------------- Konektor data publik
KONEKTOR_KONTAK = os.environ.get("KONEKTOR_KONTAK", "admin-triangulasi@example.org")
# Satu f-string agar kurung buka/tutup terlihat berpasangan (uji: test_user_agent_kurung_seimbang).
KONEKTOR_USER_AGENT = os.environ.get(
    "KONEKTOR_USER_AGENT",
    f"OneHealthTriangulasi-BRIN/0.3 (prototipe riset surveilans; data agregat publik; kontak: {KONEKTOR_KONTAK})")
KONEKTOR_JEDA_DETIK = float(os.environ.get("KONEKTOR_JEDA_DETIK", "1.5"))   # jeda minimum antar-permintaan per host
# Penyakit hewan (kode Sitrep PKH) yang mengaktifkan lapisan HEWAN untuk triangulasi ILI/SARI.
# Penyakit lain tetap ditarik & ditampilkan, tetapi tidak menyalakan lapisan.
PENYAKIT_HEWAN_RELEVAN = [p.strip() for p in os.environ.get("PENYAKIT_HEWAN_RELEVAN", "HPAI").split(",") if p.strip()]
# Indikator konteks nasional (positivitas influenza WHO FluNet di atas baseline-nya) ditampilkan pada sinyal,
# tetapi TIDAK ditambahkan ke skor 0-3 kecuali diaktifkan di sini.
KONTEKS_MASUK_SKOR = os.environ.get("KONTEKS_MASUK_SKOR", "0") == "1"
# Pemicu tambahan dari Pedoman SKDR / Permenkes 1501/2010 (aturan M3 dan M4); "0" mematikannya
ATURAN_TAMBAHAN_SKDR = os.environ.get("ATURAN_TAMBAHAN_SKDR", "1") == "1"
# JENDELA LAG skor (bawaan = perilaku semula: lingkungan pada minggu yang sama, hewan +/-2 minggu simetris).
#  LAG_LINGKUNGAN_MINGGU: lapisan lingkungan aktif bila anomali muncul pada minggu ini ATAU salah satu dari N minggu
#     sebelumnya (pendorong mendahului kasus). 0 = hanya minggu yang sama.
#  JENDELA_HEWAN_SEBELUM / JENDELA_HEWAN_SESUDAH: kejadian hewan yang dihitung = N minggu sebelum sampai M minggu sesudah
#     minggu yang dinilai (hewan biasanya MENDAHULUI manusia; "sesudah" menampung keterlambatan pelaporan).
# Nilai lag sebaiknya diperkirakan dari data sendiri: python manage.py perkiraan_lag (butuh riwayat >= 1 tahun).
LAG_LINGKUNGAN_MINGGU = int(os.environ.get("LAG_LINGKUNGAN_MINGGU", "0"))
JENDELA_HEWAN_SEBELUM = int(os.environ.get("JENDELA_HEWAN_SEBELUM", "2"))
JENDELA_HEWAN_SESUDAH = int(os.environ.get("JENDELA_HEWAN_SESUDAH", "2"))

# ---------------------------------------------------------------- Dukungan keputusan (surveilans/dukungan.py)
MINGGU_SEMENTARA = int(os.environ.get("MINGGU_SEMENTARA", "2"))        # N minggu terakhir ber-data manusia ditandai SEMENTARA
AMBANG_CAKUPAN = float(os.environ.get("AMBANG_CAKUPAN", "0.8"))        # cakupan pelapor < 80% median 4 minggu lalu -> peringatan
SARAN_AKTIF = os.environ.get("SARAN_AKTIF", "1") == "1"                # tampilkan saran tindak lanjut (dummy/SOP) bila ada
# SARAN_BERKAS (opsional): jalur berkas JSON saran; bawaan data/saran_tindak_lanjut.json (set "disahkan": true bila isinya SOP resmi)
if os.environ.get("SARAN_BERKAS"):
    SARAN_BERKAS = os.environ["SARAN_BERKAS"]

# Ringkasan mingguan lewat email (manage.py kirim_ringkasan). Bawaan: backend KONSOL (tidak mengirim sungguhan).
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "http://127.0.0.1:8000")
RINGKASAN_PENERIMA = [e.strip() for e in os.environ.get("RINGKASAN_PENERIMA", "").split(",") if e.strip()]
# Opsional: penerima per provinsi, JSON {"32": ["dinkes-jabar@contoh.go.id"], "36": [...]}; provinsi tanpa daftar -> RINGKASAN_PENERIMA
try:
    RINGKASAN_PENERIMA_PROVINSI = json.loads(os.environ.get("RINGKASAN_PENERIMA_PROVINSI", "{}") or "{}")
except ValueError:
    RINGKASAN_PENERIMA_PROVINSI = {}
EMAIL_BACKEND = os.environ.get("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "25"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "0") == "1"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "onehealth-triangulasi@localhost")

# PRIOR musiman nasional (WHO FluID) untuk aturan CADANGAN baseline manusia (surveilans/prior.py). MATI bawaan: uji pada data nyata
# 2023-2025 menunjukkan prior ini tidak lebih baik daripada tanpa prior; jalankan `manage.py bandingkan_prior` sebelum menyalakan.
# OpenAQ (arsip S3 publik; surveilans/konektor/openaq.py): jeda antar-permintaan (detik) dan jumlah minggu awal bila stasiun belum punya data
OPENAQ_JEDA_DETIK = float(os.environ.get("OPENAQ_JEDA_DETIK", "0.1"))
OPENAQ_MINGGU_AWAL = int(os.environ.get("OPENAQ_MINGGU_AWAL", "12"))
# Open-Meteo (surveilans/konektor/open_meteo.py): gratis nonkomersial, < 10.000 panggilan/hari. Anggaran harian (taksiran berbobot),
# lokasi per permintaan, jeda (detik), dan awal riwayat. SUMBER_TANPA_SKOR: sumber lingkungan yang disimpan tetapi TIDAK dinilai.
OPEN_METEO_BATAS_HARIAN = int(os.environ.get("OPEN_METEO_BATAS_HARIAN", "8000"))
OPEN_METEO_BATAS_JAM = int(os.environ.get("OPEN_METEO_BATAS_JAM", "4500"))      # batas resmi 5.000/jam (taksiran berbobot)
OPEN_METEO_TUNGGU_429 = int(os.environ.get("OPEN_METEO_TUNGGU_429", "150"))     # detik menunggu sebelum mencoba lagi setelah HTTP 429
OPEN_METEO_LOKASI = int(os.environ.get("OPEN_METEO_LOKASI", "10"))
OPEN_METEO_JEDA_DETIK = float(os.environ.get("OPEN_METEO_JEDA_DETIK", "1.0"))
OPEN_METEO_AWAL = os.environ.get("OPEN_METEO_AWAL", "2025-01-01")
SUMBER_TANPA_SKOR = tuple(s.strip() for s in os.environ.get("SUMBER_TANPA_SKOR", "open_meteo_era5").split(",") if s.strip())
PRIOR_MUSIMAN_NASIONAL = os.environ.get("PRIOR_MUSIMAN_NASIONAL", "0") == "1"
PRIOR_MIN_TAHUN = int(os.environ.get("PRIOR_MIN_TAHUN", "3"))
PRIOR_TAHUN_KECUALI = tuple(int(x) for x in os.environ.get("PRIOR_TAHUN_KECUALI", "2020,2021").split(",") if x.strip())
PRIOR_RASIO_MIN = float(os.environ.get("PRIOR_RASIO_MIN", "0.5"))
PRIOR_RASIO_MAKS = float(os.environ.get("PRIOR_RASIO_MAKS", "2.0"))
# Wilayah yang dihitung untuk lapisan lingkungan (CHIRPS/NASA POWER): kosong = semua kab/kota di master.
# Contoh membatasi: KONEKTOR_PROVINSI=32,36
KONEKTOR_PROVINSI = [p.strip() for p in os.environ.get("KONEKTOR_PROVINSI", "").split(",") if p.strip()]
# CHIRPS: "3" (bawaan, CHIRPS v3.0 final/sat; v2 berhenti diproduksi setelah Des 2026) atau "2" (data lama).
# Hujan dari NASA POWER (PRECTOTCORR, dengan pengaman GEOSIT x24). Bawaan 0: hujan = CHIRPS.
NASA_POWER_HUJAN = os.environ.get("NASA_POWER_HUJAN", "0") == "1"
CHIRPS_VERSI = os.environ.get("CHIRPS_VERSI", "3")
# Kejadian hewan BULANAN -> minggu ISO:
#   "beririsan" (bawaan): semua minggu yang beririsan dengan bulan itu (jendela lebih lebar, tidak melewatkan awal/akhir bulan)
#   "kamis": tiap minggu masuk tepat satu bulan, yaitu bulan tempat hari Kamisnya berada (aturan ISO; lebih sempit)
PKH_JENDELA = os.environ.get("PKH_JENDELA", "beririsan")
# Penjadwal Docker: 1 = ikut menarik data publik tiap Senin. Bawaan 0 sampai izin tertulis PHEOC & Ditjen PKH didapat.
KONEKTOR_PUBLIK = os.environ.get("KONEKTOR_PUBLIK", "0") == "1"

# NASA FIRMS (titik panas kebakaran): kunci gratis (MAP_KEY) dari https://firms.modaps.eosdis.nasa.gov/api/map_key/
# Simpan di .env lokal atau variabel lingkungan; JANGAN ditulis di kode atau dibagikan.
FIRMS_MAP_KEY = os.environ.get("FIRMS_MAP_KEY", "").strip()
# DHIS2 (konektor baca saja). Token = personal access token akun BACA-SAJA; simpan hanya di .env, tidak di folder portabel yang dibagikan.
DHIS2_URL = os.environ.get("DHIS2_URL", "").strip()
DHIS2_TOKEN = os.environ.get("DHIS2_TOKEN", "").strip()
DHIS2_PEMETAAN = os.environ.get("DHIS2_PEMETAAN", str(BASE_DIR / "data" / "dhis2_pemetaan.json"))
DHIS2_MINGGU_AWAL = int(os.environ.get("DHIS2_MINGGU_AWAL", "26"))
DHIS2_ARSIP = os.environ.get("DHIS2_ARSIP", "0") == "1"
DHIS2_IZINKAN_HTTP = os.environ.get("DHIS2_IZINKAN_HTTP", "0") == "1"
FIRMS_MINGGU_AWAL = int(os.environ.get("FIRMS_MINGGU_AWAL", "12"))
