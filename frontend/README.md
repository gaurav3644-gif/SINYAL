# SINYAL Next.js frontend

The public homepage, Signal map, and Forecast page run in Next.js. Django remains the source of truth for accounts, permissions, surveillance data, forecasts, uploads, exports, admin, and the other dashboard pages. Next.js proxies those Django routes on the same origin, so session and language cookies work across both interfaces.

## Run locally

On Windows, run `MULAI_NEXT.bat` from the project root. It uses `data/DATA_NYATA_publik.sqlite3`, starts Django on port 8000 and Next.js on port 3000, and installs Node dependencies on first use. Open **http://127.0.0.1:3000/**. Close the command window or press Ctrl+C to stop both servers.

For separate terminals:

```powershell
$env:SQLITE_PATH = 'C:\path\to\project\data\DATA_NYATA_publik.sqlite3'
cd app
..\python\python.exe manage.py runserver 127.0.0.1:8000
```

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

Set `DJANGO_ORIGIN` for a backend at another URL. The public-facing host should route all traffic through Next.js. Configure `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` for that host when deploying. Google OAuth's authorized callback URL should use the public-facing host and `/masuk/google/callback/`.

On Railway, deploy `frontend/` and `app/` as separate services. Give only the Next.js service a public domain. Set its `DJANGO_ORIGIN` to the Django service's private Railway address, including port 8000, before building. The frontend Dockerfile passes that address into the Next.js build and uses it for server-side session checks. See the root README for the full setup.

The remaining Django pages are reachable through Next.js' fallback proxy while they are migrated. Keep Django accessible only through the trusted proxy in a production deployment.
