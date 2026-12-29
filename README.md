# SINYAL

## Architecture

The root Dockerfile builds one deployable service. Next.js serves the public homepage, Signal map, and Forecast pages on the public port. Django serves sign-in, administration, data, exports, and the remaining dashboard pages on a loopback port inside the same container. The container applies database migrations and loads district boundaries into an empty database before starting both servers. Public surveillance records must then be imported into that database.

## Deploy on Railway

You can keep the current GitHub repository and Railway service. Push this change, then set that service's **Root Directory** to `/` (the repository root). Clear any custom Dockerfile path, build command, and start command. Railway will detect the root `Dockerfile`. Keep the public domain on this one service; it will open the Next.js homepage.

Set `DJANGO_SECRET_KEY` to a long random value in the service's Variables tab. The container sets the other application defaults. Railway's assigned public hostname is automatically accepted by Django. If you use a custom domain, also set `DJANGO_ALLOWED_HOSTS` to that hostname and `DJANGO_CSRF_TRUSTED_ORIGINS` to its full `https://` origin.

For persistent accounts and data, add a Railway PostgreSQL database and set one variable on the SINYAL service: `DATABASE_URL=${{Postgres.DATABASE_URL}}` (replace `Postgres` with the database service's exact name). Without PostgreSQL, the container uses temporary SQLite data that disappears when Railway replaces it. Uploaded files also need persistent storage for production use.

Remove old two-service variables such as `DJANGO_ORIGIN` and `FRONTEND_URL` from this service. The image connects Next.js to Django internally without either variable.

To create the first administrator on a new database, open a shell in the deployed SINYAL service and run `python manage.py createsuperuser`. No default `admin/admin` account is created. The local Windows launcher `MULAI_NEXT.bat` still runs without Docker; open `http://127.0.0.1:3000/` locally.

## Load data into a fresh Railway database

The Docker image includes the Indonesia district boundaries and loads them once when the database is empty. A new PostgreSQL database does not contain surveillance observations from a local SQLite database. After the service deploys, use Railway SSH to import public sources:

```sh
python manage.py tarik_data_publik --sumber who_fluid who_flunet
python manage.py tarik_data_publik --sumber sentinel_pkm sentinel_rs pkh_sitrep nasa_power skdr_pdf
```

## Dashboard agent

Signed-in dashboard pages include a SINYAL Agent panel. On the Signal map and Forecast pages, it uses the selected week, district or province and read-only dashboard data. It can explain missing reports and the difference between observations, signals and experimental forecasts; it cannot edit records or send notifications.

To enable it on Railway, add `OPENAI_API_KEY` as a private variable on the SINYAL service and redeploy. Keep the key out of Git and chat. `OPENAI_MODEL` is optional; the default is `gpt-4.1-mini`. The panel displays a setup message until the key is configured. Requests use the signed-in user's session and region access, and conversations are held in the browser rather than saved in the database.

## District weather forecast

The Signal map shows a current seven-day weather forecast after a signed-in user selects a district. It uses that district's stored representative coordinates and Google's Weather API. The weather dates start today and are independent of the selected historical signal-map week. Forecast weather does not change health signals or scores.

To enable the panel on Railway, enable the Google Maps Platform Weather API for a Google Cloud project and set `GOOGLE_WEATHER_API_KEY` as a private variable on the SINYAL service. Keep this key out of Git. Google requires an API key and billing for production use. If the key is absent or the service is unavailable, the dashboard shows a clear status message. The forecast is fetched only when a district is selected and is not stored in SINYAL's database. Google currently limits Weather API use for Indonesian locations to internal usage, so this feature is available only to signed-in dashboard users.

The first command supplies the national ILI/SARI series used by the trend and forecast pages. The second imports available district observations and recalculates signals. Some sources may report no recent observations or fail independently; review the Public sources page for their status. Historic private uploads and other local SQLite records require a separate migration if they are needed in production.
