# FM Global Logistics — Lead Platform

The repository contains the initial application shell for the Lead Generation & Social Profiling Platform. Business features are being added incrementally according to [`SLICES.md`](./SLICES.md). This slice adds no lead models or workflows.

## Stack

- Backend: Python 3.14, Django 6.0, Django REST Framework
- Database connection: PostgreSQL (local development through Docker Compose)
- Frontend: React, TypeScript, and Vite
- Local packaging: Docker Compose for development only

## Local setup

Requirements: Docker Compose, Python 3.14, Node.js 22.12 or newer, and npm.

1. Copy `.env.example` to `.env`. The included values are for local development only.
2. Start the local services:

   ```sh
   docker compose up --build
   ```

3. Open the frontend at <http://localhost:5173>. The API liveness endpoint is <http://localhost:8000/api/health/>.

The Compose configuration starts a local PostgreSQL container but does not apply database migrations. No business tables exist in this slice. Do not use the development settings, local secrets, or development server for production.

### Run services without Docker

Backend, in one terminal:

```sh
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=true
export DJANGO_SECRET_KEY=local-development-only
export POSTGRES_HOST=localhost
export POSTGRES_PASSWORD=local-development-only
python manage.py runserver
```

Frontend, in another terminal:

```sh
cd frontend
npm install
npm run dev
```

For the non-Docker setup, start a PostgreSQL service and set the connection variables before running Django. The health view itself does not query the database, but Django's development server checks migration state during startup and therefore needs a reachable database.

## Configuration

`DJANGO_DEBUG` defaults to `false`. When debug is disabled, `DJANGO_SECRET_KEY` must be set and the local development secret is rejected. `DJANGO_ALLOWED_HOSTS` is a comma-separated allowlist. PostgreSQL is configured with `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, and `POSTGRES_PORT`.

The health endpoint returns only `{"status":"ok"}`. It is a liveness check and does not check database readiness or expose configuration. The Vite development server proxies `/api` requests to Django.

## Current checks

```sh
cd backend && python manage.py test core
cd frontend && npm run build
```

These are slice-level smoke/build checks. S03 will establish the canonical repository-wide test and CI conventions.
