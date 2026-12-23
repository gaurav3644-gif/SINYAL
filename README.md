# SINYAL

## Architecture

The root Dockerfile builds one deployable service. Next.js serves the public homepage, Signal map, and Forecast pages on the public port. Django serves sign-in, administration, data, exports, and the remaining dashboard pages on a loopback port inside the same container. The container applies database migrations before starting both servers.

## Deploy on Railway

You can keep the current GitHub repository and Railway service. Push this change, then set that service's **Root Directory** to `/` (the repository root). Clear any custom Dockerfile path, build command, and start command. Railway will detect the root `Dockerfile`. Keep the public domain on this one service; it will open the Next.js homepage.

Set `DJANGO_SECRET_KEY` to a long random value in the service's Variables tab. The container sets the other application defaults. Railway's assigned public hostname is automatically accepted by Django. If you use a custom domain, also set `DJANGO_ALLOWED_HOSTS` to that hostname and `DJANGO_CSRF_TRUSTED_ORIGINS` to its full `https://` origin.

For persistent accounts and data, add a Railway PostgreSQL database and set one variable on the SINYAL service: `DATABASE_URL=${{Postgres.DATABASE_URL}}` (replace `Postgres` with the database service's exact name). Without PostgreSQL, the container uses temporary SQLite data that disappears when Railway replaces it. Uploaded files also need persistent storage for production use.

Remove old two-service variables such as `DJANGO_ORIGIN` and `FRONTEND_URL` from this service. The image connects Next.js to Django internally without either variable.

To create the first administrator on a new database, open a shell in the deployed SINYAL service and run `python manage.py createsuperuser`. No default `admin/admin` account is created. The local Windows launcher `MULAI_NEXT.bat` still runs without Docker; open `http://127.0.0.1:3000/` locally.
