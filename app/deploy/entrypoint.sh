#!/bin/sh
# Entrypoint container: perbarui file statis di volume "static" setiap start (agar tidak basi
# setelah rebuild image), lalu jalankan perintah utama (gunicorn / scheduler).
set -e
if [ "${COLLECTSTATIC:-1}" = "1" ]; then
  python manage.py collectstatic --noinput -v0
fi
exec "$@"
