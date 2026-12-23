#!/bin/sh
set -eu

cd /srv/app
python manage.py migrate --noinput
python manage.py muat_wilayah --if-empty
exec /usr/local/bin/supervisord -c /srv/supervisord.conf
