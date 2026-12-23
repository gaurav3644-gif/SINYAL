FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN useradd --create-home --uid 1000 app
COPY requirements.txt requirements-konektor.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-konektor.txt
COPY --chown=app:app . .
# Folder file asli unggahan & statis dibuat milik user app; volume bernama yang masih kosong
# mewarisi kepemilikan ini saat pertama dipasang.
RUN mkdir -p /app/media_privat /app/staticfiles && chown -R app:app /app/media_privat /app/staticfiles \
    && chmod 750 /app/media_privat && chmod +x /app/deploy/entrypoint.sh
USER app
RUN DJANGO_SECRET_KEY=build-only DJANGO_DEBUG=true python manage.py collectstatic --noinput
EXPOSE 8000
ENTRYPOINT ["/app/deploy/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
