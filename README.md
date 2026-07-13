# Dabble Analytics & Executive Reporting System

Internal analytics and executive reporting for Dabble — collects data from multiple platforms,
stores it in PostgreSQL, computes business KPIs, powers a React dashboard, and generates weekly
HTML executive reports. The full blueprint is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md),
which is the single source of truth for the design.

> **Current milestone — Backend Foundation (v0.1.0).** Only backend *infrastructure* is
> implemented: application wiring, configuration, logging, database session management, health
> endpoints, error handling, and Alembic. There are **no** data-source integrations, business
> logic, KPIs, database tables, reports, or dashboard yet — those arrive in later milestones.

---

## Tech stack

Python 3.12 · FastAPI · PostgreSQL · SQLAlchemy 2.x · Alembic · Pydantic v2 · pydantic-settings ·
python-dotenv · Loguru · httpx · Jinja2 · psycopg (v3).

---

## Repository layout

```
hbf-dashboards/
├── backend/            # the FastAPI backend (all code for this milestone)
│   ├── app/
│   │   ├── main.py             # FastAPI entrypoint (create_app + lifespan)
│   │   ├── core/               # config, logging, scheduler seam, exception handlers
│   │   ├── db/                 # base, engine, session, database, Alembic migrations
│   │   │   └── models/         # raw / reference / analytics ORM packages (empty — no tables yet)
│   │   ├── api/                # deps.py (DI) + system.py (/ and /health)
│   │   ├── schemas/            # Pydantic request/response models
│   │   ├── ingestion/          # source connectors        (scaffold only)
│   │   ├── transform/          # raw -> analytics jobs     (scaffold only)
│   │   ├── business_logic/     # KPI modules               (scaffold only)
│   │   ├── reports/            # weekly HTML generator      (scaffold only)
│   │   └── snapshots/          # inventory/campaign/daily-revenue snapshots (placeholders)
│   ├── tests/                  # api / ingestion / business_logic
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── .env.example
├── infra/              # docker-compose.yml + .env.example (local PostgreSQL)
├── docs/               # ARCHITECTURE.md (source of truth) + kpi_definitions.md
├── frontend/           # React app (later milestone — empty)
└── README.md
```

Every folder under `app/` maps to one stage of the pipeline in `docs/ARCHITECTURE.md §1.1`. The
`ingestion`, `transform`, `business_logic`, and `reports` packages are scaffolded (package
`__init__.py` with docstrings) but intentionally contain no implementation this milestone.

---

## Prerequisites

- **Python 3.12+**
- **PostgreSQL 14+** — either your own instance, or the bundled `infra/docker-compose.yml`
  (requires Docker).

---

## Quick start

### 1. Start PostgreSQL (optional — skip if you already have one)

```bash
cd infra
cp .env.example .env          # adjust credentials if you like
docker compose up -d
cd ..
```

### 2. Create and activate a virtual environment

```bash
cd backend
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -e ".[dev]"       # runtime + dev tools (pytest, ruff, mypy)
# or, runtime only:
pip install -e .
```

### 4. Configure the environment

```bash
cp .env.example .env
```

Edit `backend/.env` and set `DATABASE_URL` to your database. If you used the docker-compose
instance above with default values, the example URL already matches:

```
DATABASE_URL=postgresql+psycopg://dabble:dabble@localhost:5432/dabble_analytics
```

### 5. Run the API

```bash
uvicorn app.main:app --reload
```

Then open:

| URL | What |
|---|---|
| http://127.0.0.1:8000/ | Service metadata (`{"service","status","version"}`) |
| http://127.0.0.1:8000/health | Health check (`{"api","database"}`) |
| http://127.0.0.1:8000/docs | Swagger UI |
| http://127.0.0.1:8000/redoc | ReDoc |

---

## Database migrations (Alembic)

Run from the `backend/` directory. Alembic reads `DATABASE_URL` from your `.env` (via application
settings) — it is **not** stored in `alembic.ini`.

```bash
alembic upgrade head                                  # apply migrations
alembic revision --autogenerate -m "describe change"  # generate a migration from model changes
alembic current                                       # show current revision
alembic downgrade -1                                  # revert the last migration
```

> No ORM models exist yet, so autogenerate currently produces empty migrations. When models are
> added under `app/db/models/*`, import them in `app/db/migrations/env.py` so autogenerate can see
> them.

---

## Tests

```bash
cd backend
pytest
```

The included tests exercise `/` and `/health` (the latter via a dependency override, so no live
database is required).

---

## Environment variables

All configuration comes from `backend/.env` (loaded by Pydantic Settings). Nothing is hardcoded.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | **yes** | — | SQLAlchemy URL, `postgresql+psycopg://user:pass@host:5432/db` |
| `APP_NAME` | no | `Dabble Analytics Backend` | Service name shown at `/` |
| `ENVIRONMENT` | no | `development` | `development` \| `staging` \| `production` (switches log format) |
| `LOG_LEVEL` | no | `INFO` | Minimum log level for all sinks |
| `LOG_DIR` | no | `logs` | Directory for rotating file logs |
| `SQL_ECHO` | no | `false` | Echo SQLAlchemy SQL to logs (dev only) |
| `DB_CONNECT_TIMEOUT` | no | `5` | Seconds to wait for a PostgreSQL connection before failing |

`infra/.env.example` is a **separate** file consumed by docker-compose to provision the PostgreSQL
container (`POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` / `POSTGRES_PORT`); its values must
line up with `DATABASE_URL` in `backend/.env`.

---

## Design principles carried into the code

- **Shopify is the only source of revenue truth** — enforced later in the business-logic layer.
- **KPIs are never stored; they are always computed** from analytics fact tables (there is no
  precomputed KPI table).
- **Raw data is immutable** — ingestion only ever INSERTs or UPSERTs into the `raw` layer; it never
  UPDATEs or DELETEs historical rows.
- **Business logic lives in exactly one layer** — the API and the weekly report both call it, so
  the numbers can never diverge.
- **No global state** — settings are a cached factory; the engine/session pool lives on the FastAPI
  application instance (`app.state`), not in module globals.
