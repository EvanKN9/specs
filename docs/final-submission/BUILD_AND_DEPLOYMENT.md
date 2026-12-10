# SPECS - PC Build Optimization System

CS 4800, Fall 2026 | Instructor: Prof. Zaidi  
Team: Evan Nguyen and Hong An Tran  
Submission deadline: December 11, 2026

## Build and Deployment Instructions

## Scope

These instructions describe the verified local development setup for the integrated `codex/specs-final-integration` worktree. They use only the disposable local PostgreSQL database `specs_integration_dev`. They do not deploy the application or modify `specs_dev`, a Supabase database, or any remote service.

## Prerequisites

- Windows PowerShell
- Node.js and npm installed; the verified environment used Node.js 24.21.0 and npm 11.19.0.
- Python 3.12 and the existing `backend\.venv` virtual environment.
- PostgreSQL running locally on `127.0.0.1:5432`.
- A local database named `specs_integration_dev`, with a local user permitted to connect.
- Git checkout at the integrated branch.

From the repository root:

```powershell
git branch --show-current
Test-Path .\backend\.venv\Scripts\python.exe
node --version
npm --version
```

## Backend environment

The backend loads `backend\.env`. Do not overwrite an existing file. If it does not exist, copy the safe example and edit it locally:

```powershell
if (-not (Test-Path .\backend\.env)) { Copy-Item .\backend\.env.example .\backend\.env }
notepad .\backend\.env
```

Required variable names:

```text
DATABASE_URL=postgresql+psycopg://<local-user>:<local-password>@127.0.0.1:5432/specs_integration_dev
SUPABASE_URL=<project-url-for-real-authentication>
SUPABASE_JWT_AUDIENCE=authenticated
GEMINI_API_KEY=<key-for-approved-live-Advisor-requests>
GEMINI_MODEL=gemini-3.1-flash-lite
GEMINI_TIMEOUT_SECONDS=20
GEMINI_ENABLE_EXPLANATIONS=false
SPECS_FRONTEND_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

Do not commit `backend\.env`, passwords, API keys, access tokens, or connection strings containing credentials.

## Database initialization

Before any database operation, verify that the effective target is the disposable local database. Do not continue if the target is not exactly `127.0.0.1:5432/specs_integration_dev`.

```powershell
Push-Location .\backend
try {
  & .\.venv\Scripts\python.exe -c "from app.config import Settings; from sqlalchemy.engine import make_url; u=make_url(Settings.from_environment().database_url); assert (u.host, u.port, u.database) == ('127.0.0.1', 5432, 'specs_integration_dev'), 'Refusing: unexpected database target'; print(f'{u.host}:{u.port}/{u.database}')"
  & .\.venv\Scripts\python.exe -m alembic upgrade head
}
finally { Pop-Location }
& .\backend\.venv\Scripts\python.exe -m backend.scripts.import_components
```

The migration chain must finish at revision `20261124_05`. The importer downloads the committed-source catalog, imports the supplemental cooler dataset, and applies the committed illustrative pricing fixture. The expected catalog count is 132 components. Prices are illustrative and are not live retailer prices.

## Launch the backend

Open PowerShell 1 at the repository root:

```powershell
& .\backend\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/health
```

## Launch the frontend

Open PowerShell 2 at the repository root:

```powershell
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` requests to Uvicorn on port 8000.

## Automated verification

Backend:

```powershell
& .\backend\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Frontend:

```powershell
npm test
```

Safe browser suites, using mocked authentication/API responses or signed-out behavior:

```powershell
npx playwright test e2e/frontend-flows.spec.js e2e/signed-out.spec.js
```

The documented evidence is 84 backend tests, 22 frontend tests, and 10 safe Playwright tests passed on December 9, 2026. Live Supabase/Gemini tests are separate manual checks and are not represented by those automated totals.

## Manual verification boundary

With approved credentials, a human may verify live Supabase account creation/sign-in, authenticated build save, refresh/reload persistence, and one successful Gemini Advisor request. Record these separately from automated results. Do not run cross-user private-build tests without explicit approval; the final package currently marks that evidence unverified.

## Troubleshooting

- `Refusing: unexpected database target`: stop and inspect `backend\.env`; do not run migrations or import until the target is the disposable local database.
- `alembic` cannot connect: confirm PostgreSQL is running, the local database exists, and the local credentials in `DATABASE_URL` are correct.
- Catalog import fails: confirm the backend virtual environment is used and that the importer can reach the source dataset; use `--input <local-json>` only with an approved local dataset.
- Frontend cannot reach the API: confirm Uvicorn is listening on port 8000 and Vite is using port 5173.
- Authentication fails: verify `SUPABASE_URL` and `SUPABASE_JWT_AUDIENCE`; never paste a token into source or documentation.
- Advisor is unavailable: verify the model/key variable names, provider availability, and bounded timeout/retry settings. Do not rotate keys or make billable requests without approval.
