# SPECS — PC Build Optimization System

SPECS is a web application for planning, evaluating, and saving personal-computer builds. It helps a user move from a natural-language build goal or budget to a concrete component configuration, while making compatibility constraints visible before parts are selected or replaced.

This repository contains the integrated CS 4800 implementation for Fall 2026. It is a local development and evaluation system, not a publicly deployed or production-certified service.

## What is implemented

- **Component catalog** — Browse the imported PC component catalog by hardware category.
- **Manual PC Builder** — Select, replace, compare, and review components in a guided build workflow.
- **Compatibility validation** — Check selected hardware against the implemented compatibility rules and surface validation errors.
- **Budget-based recommendations** — Generate deterministic configurations from a build brief and budget constraints.
- **Gemini AI Advisor** — Interpret a natural-language request and call the deterministic recommendation tool; optionally request a bounded explanation from Gemini.
- **Supabase authentication** — Sign up, sign in, sign out, and maintain an authenticated browser session through Supabase.
- **Saved builds** — Persist authenticated builds in PostgreSQL, reload them after refresh, rename or update them, import builds, and delete builds.

The verified local catalog contains 132 components. Component prices are illustrative dataset values and should not be treated as live retail prices.

## Architecture

The React/Vite frontend communicates with the FastAPI backend through the `/api` proxy. FastAPI uses SQLAlchemy for PostgreSQL access, Alembic for schema migrations, and a repository/service boundary for catalog, compatibility, recommendation, authentication, and saved-build operations.

The Gemini Advisor is an interpretation layer. Gemini translates the user’s natural-language request into a structured recommendation-tool call and may provide an explanation. The deterministic optimizer and compatibility engine remain responsible for selecting components, calculating the build result, and validating compatibility. Gemini does not replace those deterministic checks.

```text
React/Vite frontend
        │
        ▼
FastAPI API ── SQLAlchemy ── PostgreSQL
     │
     ├── Supabase JWT verification
     ├── deterministic optimizer and compatibility engine
     └── Gemini Advisor interpretation/explanation boundary
```

## Technology stack

- React and Vite
- FastAPI and Python
- PostgreSQL
- SQLAlchemy and Alembic
- Supabase Authentication
- Google Gemini API
- Vitest, Testing Library, pytest, and Playwright

## Local setup

Use the verified setup instructions in [BUILD_AND_DEPLOYMENT.md](docs/final-submission/BUILD_AND_DEPLOYMENT.md). They cover prerequisites, the disposable local PostgreSQL database, environment-variable names, Alembic migrations, catalog import, backend and frontend startup, automated tests, and troubleshooting.

At a high level:

1. Install Node.js/npm and use the existing Python virtual environment under `backend/.venv`.
2. Configure `backend/.env` locally with the required database, Supabase, and Gemini settings. Do not commit that file or its credentials.
3. Verify the target is the disposable local database `127.0.0.1:5432/specs_integration_dev`.
4. Apply migrations and import the catalog.
5. Start FastAPI on `127.0.0.1:8000` and Vite on `127.0.0.1:5173`.

The complete commands and safety checks are maintained in the linked build guide.

## Testing

The final documentation package records the verified automated evidence:

- 84 backend tests passed.
- 22 frontend tests passed.
- 10 safe Playwright tests passed using mocked authentication/API responses or signed-out behavior.

Live Supabase account flows, authenticated persistence, and successful Gemini generation are documented separately as manual verification items. They are not included in the automated totals. Run the documented test commands only with appropriate local configuration and approved credentials.

## Documentation

The complete CS 4800 submission package is in [`docs/final-submission/`](docs/final-submission/):

- [Project Charter](docs/final-submission/01_SPECS_Project_Charter.pdf)
- [Software Requirements Specification](docs/final-submission/02_SPECS_Software_Requirements_Specification.pdf)
- [Use-Case Specification](docs/final-submission/03_SPECS_Use_Case_Specification.pdf)
- [Software Design Specification](docs/final-submission/04_SPECS_Software_Design_Specification.pdf)
- [Test Plan and Traceability](docs/final-submission/05_SPECS_Test_Plan_and_Traceability.pdf)
- [Test Cases](docs/final-submission/06_SPECS_Test_Cases.pdf)
- [Test Results](docs/final-submission/07_SPECS_Test_Results.pdf)
- [Release Notes](docs/final-submission/08_SPECS_Release_Notes.pdf)
- [Submission Checklist](docs/final-submission/09_SPECS_Submission_Checklist.pdf)
- [Editable documents and workbooks](docs/final-submission/)

## Known limitations

- The catalog is a fixed imported dataset; prices are illustrative rather than live market data.
- Compatibility validation covers the rules implemented in the current engine, not every physical, firmware, thermal, electrical, or vendor-specific constraint.
- Gemini availability depends on provider credentials, quota, model availability, and network conditions. Transient provider failures are surfaced as a bounded unavailable response.
- Cross-user security isolation and some live authenticated flows remain manual or unverified evidence items.
- No production deployment, production monitoring, operational backup process, or production security certification is claimed.
- Planned or partially implemented requirements remain identified as such in the requirements and traceability documents.

## Team

**Evan Nguyen** and **Hong An Tran**  \
CS 4800 · Fall 2026 · Prof. Zaidi  \
Final submission: December 11, 2026

The release documentation records contribution evidence from the repository history without assigning unsupported formal roles.
