# OrbitHR

Multi-tenant HRMS for manufacturing companies in India. Django core, Go device gateway, React web app (in progress).

## Layout
- `backend/` Django modular monolith (`core`, `accounts`, `org`, `people`)
- `gateway/` Go service that receives attendance punches from devices
- `PROJECT.md` goal, status, upcoming work and history (read first)
- `docs/ARCHITECTURE.md` whole platform and database structure, built and planned
- `web/` React + TypeScript + Tailwind app: sign-in, employee list, command palette (Ctrl K)
- `docs/adr/` architecture decisions

To run it on your computer with demo data, follow `RUNNING.md`.

## Run the checks
    make test      # backend (needs PostgreSQL, see below), gateway and web
    make lint

The backend tests need a PostgreSQL 16 where the application role is **not** a superuser
(otherwise row-level security is bypassed and the tenancy tests fail on purpose).
Set `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `DJANGO_DEBUG=1`.
The role also needs CREATEDB so pytest can create its test database.

## Try it locally
    cp .env.example .env   # then edit the secrets
    docker compose up --build
    docker compose exec backend python manage.py create_tenant acme "Acme Industries" --admin hr
    docker compose exec backend python manage.py seed_demo acme

Log in with company code `acme`, the admin username and the password you chose.

Note: the Compose and Docker files have not been run yet (no Docker available where they were written).

## Run the web app
    cd backend && python manage.py runserver     # API on :8000
    cd web && npm install && npm run dev         # app on :5173, proxies /api to Django

Sign in with the company code, username and password from `create_tenant`.
