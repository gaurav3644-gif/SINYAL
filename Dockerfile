FROM node:22-bookworm-slim AS frontend-build

WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Rewrites point to Django on the loopback interface in the same container.
ENV DJANGO_ORIGIN=http://127.0.0.1:18000
RUN npm run build

FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=false \
    DJANGO_SSL_REDIRECT=false \
    DJANGO_ORIGIN=http://127.0.0.1:18000 \
    SQLITE_PATH=/srv/data/DATA_CONTOH_SINTETIS_demo.sqlite3 \
    HOSTNAME=0.0.0.0 \
    PORT=3000

RUN apt-get update \
    && apt-get install -y --no-install-recommends libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app

WORKDIR /srv/app
COPY app/requirements.txt app/requirements-konektor.txt /tmp/
RUN pip install --no-cache-dir -r /tmp/requirements.txt -r /tmp/requirements-konektor.txt 'supervisor>=4.2,<5'

COPY --chown=app:app app/ /srv/app/
COPY --from=frontend-build /usr/local/bin/node /usr/local/bin/node
COPY --from=frontend-build --chown=app:app /build/frontend/.next/standalone/ /srv/frontend/
COPY --from=frontend-build --chown=app:app /build/frontend/.next/static/ /srv/frontend/.next/static/
COPY --chown=app:app deploy/supervisord.conf /srv/supervisord.conf
COPY --chown=app:app deploy/start.sh /srv/start.sh
RUN chmod +x /srv/start.sh \
    && mkdir -p /srv/app/media_privat /srv/app/staticfiles /srv/data \
    && chown -R app:app /srv/app/media_privat /srv/app/staticfiles /srv/data

USER app
RUN DJANGO_SECRET_KEY=build-only DJANGO_DEBUG=true python manage.py collectstatic --noinput -v0

EXPOSE 3000
CMD ["/srv/start.sh"]
