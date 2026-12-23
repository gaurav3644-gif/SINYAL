# SINYAL

## Architecture

SINYAL has two services. Next.js in `frontend/` owns the public homepage, Signal map, and Forecast pages. Django in `app/` owns authentication, administration, data, exports, and the remaining dashboard pages. Next.js forwards those backend routes on the same public origin so browser sessions and CSRF protection work across pages. PostgreSQL stores persistent application data.

## Deploy on Railway

Create two services from this repository:

| Service | Root Directory | Dockerfile | Public domain |
| --- | --- | --- | --- |
| Frontend | `/frontend` | `frontend/Dockerfile` | Yes; use this as the SINYAL URL |
| Backend | `/app` | `app/Dockerfile` | No; reachable on Railway's private network |

Clear any custom start command on both services. Name the backend service `sinyal-backend`, or substitute its actual service name below.

Set `DJANGO_ORIGIN=http://sinyal-backend.railway.internal:8000` on the **frontend** service. This value must be present when Railway builds the frontend because Next.js resolves route rewrites during its build. After changing it, redeploy the frontend.

Set these on the **backend** service:

| Variable | Value |
| --- | --- |
| `DJANGO_DEBUG` | `false` |
| `DJANGO_SECRET_KEY` | A long random secret kept out of Git |
| `DJANGO_ALLOWED_HOSTS` | The frontend public hostname and `sinyal-backend.railway.internal` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | The frontend public HTTPS origin |
| `DJANGO_SSL_REDIRECT` | `false` (the internal Next.js to Django request uses HTTP) |

Add a Railway PostgreSQL service. Set `DB_ENGINE=postgres` on the backend and map the database's `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGHOST`, and `PGPORT` to `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`. `app/railway.toml` runs migrations before each backend deployment, and Django's existing entrypoint runs `collectstatic`. Uploaded files need persistent storage before production use.

The local Windows launcher `MULAI_NEXT.bat` starts both services without Docker. Open `http://127.0.0.1:3000/` locally.
