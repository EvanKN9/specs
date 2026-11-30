# PartsFoundry

PartsFoundry is an interactive React/Vite proof-of-concept (OPTION 2) for CS4800
Software Engineering class project.

The prototype demonstrates a guided PC-building workflow:

1. Define a build brief
2. Generate a recommended configuration
3. Inspect compatibility
4. Replace components
5. Review the effects of component changes

## Running the Prototype

Requirements:
- Node.js
- npm

Install dependencies:

```bash
npm install
```

## Start Development Server

```bash
npm run dev
```

## Running locally

Use two PowerShell terminals from the repository root. The frontend proxies `/api`
requests to the backend, so both processes must be running.

Terminal 1 — FastAPI:

```powershell
backend\.venv\Scripts\python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Verify it at http://127.0.0.1:8000/api/v1/health.

Terminal 2 — Vite:

```powershell
npm run dev
```

If Vite reports `Error: connect ECONNREFUSED 127.0.0.1:8000` for an `/api` request,
FastAPI is not listening on port 8000. Start Terminal 1 and check the health URL before
reloading the frontend.

When FastAPI is run with `--reload`, requests already in flight can briefly fail while
the worker restarts. The frontend shows “Can't reach the server. Check that the backend
is running.” and its Retry action recovers after the health URL is available again.

## Browser tests

The browser suite starts the backend and frontend when their ports are free. Traces,
videos, and automatic failure screenshots are disabled. Explicit screenshots mask
account fields; the contact sheet and redacted server logs are in `e2e-artifacts/`.

```powershell
npm install
$env:PLAYWRIGHT_BROWSERS_PATH = '0'
npx playwright install chromium
npm run test:e2e
```

The `frontend-*` journeys use a mocked account and API and never write Supabase data.
The live public API test reads the real catalog through the Vite proxy. Set
`TEST_USER_A_EMAIL` and `TEST_USER_A_PASSWORD` in the environment launching the tests,
or in `e2e/.env.local` (the runner checks that Git ignores it). Live tests fail rather
than use mocks when credentials are missing. They delete only builds they created
and do not write tokens or browser session state to artifacts. Optional
`TEST_USER_B_EMAIL` and `TEST_USER_B_PASSWORD` enable cross-user isolation checks.

For an isolated run with owned server logs while existing development servers are running:

```powershell
$env:E2E_OWN_SERVERS = '1'
$env:E2E_BACKEND_PORT = '8001'
$env:E2E_FRONTEND_PORT = '5174'
npm run test:e2e
```

To run only the real Supabase API and account journeys, with no mocked responses,
set the same isolated-port variables above and run:

```powershell
$env:E2E_LIVE_ONLY = '1'
npm run test:e2e
```

The API test first checks the project JWKS, authenticated/anonymous saved-builds
responses, and the test user's database row. The browser journey then checks real
login, saves, edits, comparison, import, persistence, and cleanup. Redacted evidence
is in `e2e-artifacts/real-auth-api.json` and `real-account-summary.json`.

## Supabase email confirmation

When email confirmation is enabled, Supabase's default email service only delivers to
team addresses and is capped at two messages per hour. Configure custom SMTP before
turning confirmation back on for general users.

## Backend setup

The first FastAPI backend milestone and its exact Windows PowerShell setup, run, and test commands are documented in [backend/README.md](backend/README.md).
