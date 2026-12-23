#!/bin/sh
set -eu

cd /srv/app
python manage.py migrate --noinput
exec /usr/local/bin/supervisord -c /srv/supervisord.conf
