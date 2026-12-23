#!/usr/bin/env bash
# Backup harian terenkripsi: dump PostgreSQL + file asli unggahan.
# - Enkripsi dengan `age` memakai KUNCI PUBLIK (kunci privat TIDAK disimpan di server).
# - Salinan offsite via `rclone` (opsional, bila BACKUP_RCLONE_REMOTE diisi).
# Variabel di .env:
#   BACKUP_AGE_RECIPIENT=age1....        (wajib)
#   BACKUP_RCLONE_REMOTE=offsite:bucket/onehealth   (opsional)
#   BACKUP_RETENSI_HARI=14               (opsional, default 14)
#   BACKUP_DIR=/var/backups/onehealth    (opsional)
# Cron (user deploy):  15 2 * * * /opt/onehealth/deploy/backup_db.sh >> /var/log/onehealth-backup.log 2>&1
set -euo pipefail
umask 077

PROJ="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJ"

ambil() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- || true; }
PGUSER="$(ambil POSTGRES_USER)"; PGDB="$(ambil POSTGRES_DB)"
RECIPIENT="$(ambil BACKUP_AGE_RECIPIENT)"
REMOTE="$(ambil BACKUP_RCLONE_REMOTE)"
RETENSI="$(ambil BACKUP_RETENSI_HARI)"; RETENSI="${RETENSI:-14}"
DIR="$(ambil BACKUP_DIR)"; DIR="${DIR:-/var/backups/onehealth}"

[ -n "$RECIPIENT" ] || { echo "BACKUP_AGE_RECIPIENT belum diisi di .env" >&2; exit 1; }
command -v age >/dev/null || { echo "age belum terpasang: sudo apt install age" >&2; exit 1; }

mkdir -p "$DIR"
TS="$(date +%Y%m%d-%H%M%S)"
DB_OUT="$DIR/db-$TS.dump.age"
MEDIA_OUT="$DIR/media-$TS.tgz.age"

echo "[$(date -Is)] dump database $PGDB ..."
docker compose exec -T db pg_dump -U "$PGUSER" -d "$PGDB" -Fc | age -r "$RECIPIENT" -o "$DB_OUT"

echo "[$(date -Is)] arsip file asli unggahan ..."
# arsip_publik/ (salinan berkas sumber publik, ratusan MB, dapat diunduh ulang; hash SHA-256 tersimpan di DB) tidak ikut
# backup harian. Set BACKUP_ARSIP_PUBLIK=1 untuk menyertakannya.
EXCL="--exclude=./arsip_publik"; [ "${BACKUP_ARSIP_PUBLIK:-0}" = "1" ] && EXCL=""
docker compose exec -T web sh -c "cd /app/media_privat 2>/dev/null && tar $EXCL -czf - . || tar -czf - -T /dev/null" \
  | age -r "$RECIPIENT" -o "$MEDIA_OUT"

# Sanity check: file tidak kosong
for f in "$DB_OUT" "$MEDIA_OUT"; do [ -s "$f" ] || { echo "Backup kosong: $f" >&2; exit 1; }; done

if [ -n "$REMOTE" ]; then
  echo "[$(date -Is)] salin ke offsite $REMOTE ..."
  rclone copy "$DIR" "$REMOTE" --include "*-$TS.*" --no-traverse
fi

find "$DIR" -type f -name '*.age' -mtime +"$RETENSI" -delete
echo "[$(date -Is)] selesai: $(basename "$DB_OUT"), $(basename "$MEDIA_OUT")"
