#!/usr/bin/env bash
# Menjalankan dashboard lokal (SQLite). Linux/macOS. Padanan JALANKAN_DASHBOARD.bat / JALANKAN_DEMO_SINTETIS.bat.
#   ./jalankan_demo.sh                 -> DATA CONTOH/SINTETIS  (DATA_CONTOH_SINTETIS_demo.sqlite3)
#   TARIK_PUBLIK=1 ./jalankan_demo.sh  -> DATA NYATA publik     (DATA_NYATA_publik.sqlite3; start pertama ±15–25 menit)
set -euo pipefail
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt
.venv/bin/pip install -q -r requirements-konektor.txt || echo "[peringatan] paket konektor opsional gagal dipasang (CHIRPS/SKDR PDF)."
DB_NYATA="$PWD/DATA_NYATA_publik.sqlite3"
DB_CONTOH="$PWD/DATA_CONTOH_SINTETIS_demo.sqlite3"
.venv/bin/python scripts/periksa_db_lama.py "$DB_NYATA" "$DB_CONTOH"
[ -f "$DB_CONTOH" ] && SQLITE_PATH="$DB_CONTOH" .venv/bin/python manage.py migrate --noinput -v0
if [ "${TARIK_PUBLIK:-0}" = "1" ]; then
  export SQLITE_PATH="$DB_NYATA"
else
  export SQLITE_PATH="$DB_CONTOH"
fi
.venv/bin/python manage.py migrate --noinput -v0
.venv/bin/python manage.py siapkan_db     # 514 wilayah, akun demo, data awal (publik atau contoh) bila masih kosong
echo "Buka http://127.0.0.1:8000  (login: analis / Demo-Analis-2026)  basis data: $SQLITE_PATH"
.venv/bin/python manage.py runserver 127.0.0.1:8000
