# Dabble Analytics & Executive Reporting System

Internal analytics and executive reporting for Dabble — collects data from multiple platforms,
stores it in PostgreSQL, computes business KPIs, powers a React dashboard, and generates weekly HTML
executive reports. The full blueprint is in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), the single
source of truth for the design.

**Documentation index**

| Doc | What it covers |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Full system blueprint & data model (source of truth) |
| [docs/DATA_ACCESS_LAYER.md](docs/DATA_ACCESS_LAYER.md) | DTO / Mapper / Repository / Transaction / Ingestion framework |
| [docs/INTEGRATION_SDK.md](docs/INTEGRATION_SDK.md) | Reusable HTTP client: auth / retry / rate limit / pagination / metrics |
| [docs/SHOPIFY_INFRASTRUCTURE.md](docs/SHOPIFY_INFRASTRUCTURE.md) | Shopify connector infrastructure (config, client, dry-run, health) |
| [docs/META_INFRASTRUCTURE.md](docs/META_INFRASTRUCTURE.md) | Meta Ads connector infrastructure (validates the SDK is connector-agnostic) |
| [docs/CONNECTOR_GUIDE.md](docs/CONNECTOR_GUIDE.md) | How to build a new source connector |
| [docs/BUSINESS_LOGIC_ARCHITECTURE.md](docs/BUSINESS_LOGIC_ARCHITECTURE.md) | KPI engine: context · calculators · registry · dependency graph · engine |
| [docs/METRIC_DEFINITIONS_ARCHITECTURE.md](docs/METRIC_DEFINITIONS_ARCHITECTURE.md) | Metric definitions: the canonical description of every KPI, and how dashboards render from it |
| [docs/SHOPIFY_LIVE_SETUP.md](docs/SHOPIFY_LIVE_SETUP.md) | Credentials + `.env` for the first live Shopify connection |
| [docs/SHOPIFY_CHECKLIST.md](docs/SHOPIFY_CHECKLIST.md) | Pre-flight checklist before the first live sync |
| [docs/LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md) | Detailed local setup, running, testing, debugging |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Record |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Milestones — done and remaining |
| [docs/releases/](docs/releases/) | Per-release notes and point-in-time project snapshots |
| [docs/kpi_definitions.md](docs/kpi_definitions.md) | KPI catalogue (definitions filled in with the KPI engine) |

---

## Completed milestones

| # | Milestone | Scope | Status |
|---|---|---|---|
| 1 | Architecture | Full system blueprint & data model (`ARCHITECTURE.md` v1.3) | ✅ |
| 2 | Backend Foundation | FastAPI app, config, logging, DI, health endpoints, Alembic | ✅ |
| 3 | Database Layer | 32 SQLAlchemy 2.x models + migrations (verified on PostgreSQL 17) | ✅ |
| 4 | Data Access & Ingestion Framework | DTO · Mapper · Repository · Transaction Manager · Ingestion | ✅ |
| 5 | Integration SDK | Reusable HTTP client: auth · retry · rate limit · pagination · metrics | ✅ |
| 5A | Shopify Infrastructure | Config · auth · client · endpoints · paginator · retry · validator · metrics · health · dry-run | ✅ |
| 5A.5 | Shopify Verification | Verification + dry-run CLIs, live-setup guide, pre-flight checklist | ✅ |
| 5B | Shopify Orders Streaming Pipeline | `ShopifyStreamingJob` (per-page transactions · checkpoints · resume) + `ShopifyOrdersJob` | ✅ |
| 5C | Shopify Product Catalog | `ShopifyProductsJob` · `ShopifyCollectionsJob` · `ShopifyInventoryJob` (dated snapshot, ADR-022) | ✅ |
| 5D | Shopify Completion | `ShopifyCustomersJob` · `ShopifyRefundsJob` · `ShopifyTransactionsJob` · `ShopifyConnector` · `shopify_sync.py` CLI | ✅ |
| — | Project Hardening | Dev scripts, config/startup validation, health/ready/version, logging | ✅ |

Current release: `v0.5.0` — see [docs/releases/v0.5.0.md](docs/releases/v0.5.0.md) and
[docs/ROADMAP.md](docs/ROADMAP.md) for what's next.

---

## Current architecture

Data flows in one direction. Revenue only ever originates from Shopify; the dashboard and the weekly
report call the **same** business-logic layer, so numbers can never diverge.

```
Data Sources         Shopify · Meta Ads · Google Ads · (future: Amazon/Blinkit/FirstCry · Shopflo/BIK)
      ↓
Ingestion            connector -> DTO -> Mapper -> Repository -> Transaction Manager   [framework M4; Shopify orders live, M5B]
      ↓
PostgreSQL           raw (immutable) -> reference -> analytics (cleaned facts)          [32 tables, M3+]
      ↓
Business Logic       KPIs computed on demand, never stored                             (next milestones)
      ↓
API + Report Gen     one calculation layer, two consumers                             (next milestones)
      ↓
React Dashboard + Weekly HTML Report                                                   (next milestones)
```

Four PostgreSQL schemas: `raw` (verbatim, append-only), `ref` (dimensions/config), `analytics`
(cleaned facts — **no KPI tables**), `system` (ETL/report bookkeeping + ingestion watermarks).

---

## Tech stack

Python 3.12 · FastAPI · PostgreSQL 14+ · SQLAlchemy 2.x · Alembic · Pydantic v2 · pydantic-settings ·
python-dotenv · Loguru · httpx · Jinja2 · psycopg (v3). Dev tooling: pytest · ruff · mypy (strict).

---

## Project structure

```
hbf-dashboards/
├── backend/
│   ├── app/
│   │   ├── main.py               # FastAPI entrypoint (create_app + lifespan)
│   │   ├── exceptions.py         # data-access exception hierarchy (framework-agnostic)
│   │   ├── core/                 # config, logging, constants, scheduler seam, HTTP exception handlers
│   │   ├── db/                   # base, engine, session, database, enums, mixins
│   │   │   ├── models/           # raw(17) · reference(7) · analytics(4) · system(4)  = 32 tables
│   │   │   └── migrations/       # Alembic (initial schema + source_sync_state)
│   │   ├── dto/                  # Pydantic DTOs — BaseDTO + Shopify DTOs           [M4, M5B]
│   │   ├── mappers/              # BaseMapper + Shopify order fan-out mapper        [M4, M5B]
│   │   ├── repositories/         # BaseRepository/GenericRepository + UPSERT        [M4]
│   │   ├── transactions/         # TransactionManager                              [M4]
│   │   ├── ingestion/            # connector framework (config/results/history/jobs) [M4 — frozen]
│   │   │   ├── checkpoint.py     # CheckpointStore -> system.source_sync_state      [M5B]
│   │   │   └── shopify/          # ShopifyStreamingJob + orders [M5B]
│   │   │                         #   · products · collections · inventory jobs      [M5C]
│   │   │                         #   · customers · ShopifyPerOrderJob (refunds/transactions)
│   │   │                         #   · ShopifyConnector (runs all 7 in order)       [M5D]
│   │   ├── integrations/         # Integration SDK: auth · http · retry · ratelimit · pagination · metrics [M5]
│   │   │   └── shopify/          # client · endpoints · paginator · validator · health · dry-run · verify [M5A]
│   │   ├── services/             # per-platform service scaffold (shopify/meta/…)   (scaffold)
│   │   ├── api/                  # deps.py (DI) + system.py (/ · /health · /ready · /version)
│   │   ├── schemas/              # Pydantic request/response models
│   │   ├── transform/            # raw -> analytics jobs         (scaffold)
│   │   ├── business_logic/       # KPI modules                    (scaffold)
│   │   ├── reports/              # weekly HTML generator + builders (scaffold)
│   │   └── snapshots/            # inventory/campaign/daily-revenue (placeholders)
│   ├── tests/                    # api · dto · mappers · repositories · transactions · integrations · ingestion
│   ├── scripts/                  # setup/run/test/lint/typecheck/migrate wrappers + shopify_dry_run.py
│   ├── alembic.ini · pyproject.toml · .env.example
├── infra/                        # docker-compose.yml + .env.example (local PostgreSQL)
├── docs/                         # architecture, data-access, connector guide, decisions, roadmap, …
├── frontend/                     # React app (later milestone — empty)
└── README.md
```

Every folder under `app/` maps to one stage of the pipeline in `docs/ARCHITECTURE.md §1.1`.
`transform`, `business_logic`, and `reports` are scaffolded (docstring `__init__.py`) pending their
milestones.

---

## Running locally

Full details in [docs/LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md). The short version:

```bash
# 1. Database — bring up PostgreSQL (or use your own; see Database setup below)
cd infra && cp .env.example .env && docker compose up -d && cd ..

# 2. Backend — virtual environment + dependencies
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows PowerShell   (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"

# 3. Configure
cp .env.example .env                 # then set DATABASE_URL

# 4. Create the schema, then run
alembic upgrade head
uvicorn app.main:app --reload
```

Then open:

| URL | What |
|---|---|
| http://127.0.0.1:8000/ | Service metadata |
| http://127.0.0.1:8000/health | Health: api · database · version · environment · timestamp · migration |
| http://127.0.0.1:8000/ready | Readiness: database connectivity · migration applied · configuration |
| http://127.0.0.1:8000/version | Version: app · git sha · build timestamp · python |
| http://127.0.0.1:8000/docs | Swagger UI |

---

## Convenience scripts

Instead of typing the commands by hand, use the wrappers in `backend/scripts/` (run from `backend/`).
They pick up the project virtualenv automatically.

| Task | PowerShell (Windows) | Bash (macOS/Linux) | Make |
|---|---|---|---|
| Set up venv + deps | `.\scripts\setup.ps1` | `./scripts/setup.sh` | `make install` |
| Run the dev server | `.\scripts\run.ps1` | `./scripts/run.sh` | `make run` |
| Run tests | `.\scripts\test.ps1` | `./scripts/test.sh` | `make test` |
| Lint (ruff) | `.\scripts\lint.ps1 -Fix` | `./scripts/lint.sh --fix` | `make lint` |
| Type-check (mypy) | `.\scripts\typecheck.ps1` | `./scripts/typecheck.sh` | `make typecheck` |
| Apply migrations | `.\scripts\migrate.ps1` | `./scripts/migrate.sh` | `make migrate` |
| Roll back one migration | `.\scripts\rollback.ps1` | — | `make rollback` |
| Reset the database (drop + recreate) | `.\scripts\reset_database.ps1` | — | — |
| Shopify sync (health/dry-run/limited/full/resume) | `python scripts\shopify_sync.py --health` | `python scripts/shopify_sync.py --health` | — |
| Shopify go-live sequence | `.\scripts\shopify_validate.ps1` | — | — |

The Makefile targets `.venv/bin/python` (Unix layout); on native Windows use the PowerShell scripts.

---

## Database setup

The backend needs a PostgreSQL database and a `DATABASE_URL` pointing at it.

- **Option A — docker-compose (recommended):** `cd infra && cp .env.example .env && docker compose up -d`
  provisions `postgres:16` on port 5432 with the credentials in `infra/.env`. The default
  `DATABASE_URL` in `backend/.env.example` already matches it.
- **Option B — your own PostgreSQL:** create a database and point `DATABASE_URL` at it, e.g.
  `postgresql+psycopg://user:password@localhost:5432/dabble_analytics`.

`DATABASE_URL` uses the psycopg v3 driver (`postgresql+psycopg://`). The four schemas
(`raw`/`ref`/`analytics`/`system`) and all tables are created by the Alembic migration — you do not
create them by hand.

---

## Migration commands (Alembic)

Run from the `backend/` directory. Alembic reads `DATABASE_URL` from your `.env` (via application
settings); it is **not** stored in `alembic.ini`.

```bash
alembic upgrade head                                  # create/upgrade all schemas + tables
alembic downgrade base                                # drop everything this project created
alembic current                                       # show the applied revision
alembic history                                       # list revisions
alembic revision --autogenerate -m "describe change"  # generate a migration after changing models
```

> After adding or changing a model, autogenerate a migration and review it before committing. New
> model modules must be imported so `app/db/migrations/env.py` sees them (it imports
> `app.db.models`, whose package `__init__` re-exports every model).

---

## Testing commands

```bash
cd backend
pytest                       # full suite; uses in-memory SQLite by default
ruff check app tests         # lint
mypy app                     # strict type-check
```

Some data-access tests use PostgreSQL-only SQL (`INSERT ... ON CONFLICT`) and are **skipped** on
SQLite. To run the whole suite against real PostgreSQL, point `TEST_DATABASE_URL` at a throwaway
database:

```bash
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/dabble_test pytest
```

---

## Development workflow

1. Branch off `main` (never commit straight to `main`).
2. Make the change. Keep one responsibility per module; do not put business logic in models.
3. `ruff check app tests --fix` — lint + autofix.
4. `mypy app` — must be clean (strict).
5. `pytest` — must pass (run the PostgreSQL variant if you touched persistence).
6. If you changed a model: `alembic revision --autogenerate -m "..."`, review the migration, and
   verify `alembic upgrade head` / `downgrade base` round-trip.
7. Commit with a descriptive message; open a PR into `main`.

**On Windows (PowerShell)** the same steps have one-command wrappers (see *Convenience scripts*):
`.\scripts\lint.ps1 -Fix` → `.\scripts\typecheck.ps1` → `.\scripts\test.ps1`, and
`.\scripts\migrate.ps1` after a model change. On Unix/macOS use the `.sh` scripts or
`make lint typecheck test migrate`.

Do not commit `.env` (only `.env.example` is tracked). Never store secrets in the repo.

---

## Environment variables

All configuration comes from `backend/.env` (loaded by Pydantic Settings). Nothing is hardcoded.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | **yes** | — | SQLAlchemy URL, `postgresql+psycopg://user:pass@host:5432/db` |
| `APP_NAME` | no | `Dabble Analytics Backend` | Service name shown at `/` |
| `APP_PORT` | no | `8000` | Port the local dev server binds to (used by the run scripts) |
| `ENVIRONMENT` | no | `development` | `development` \| `staging` \| `production` (switches log format) |
| `LOG_LEVEL` | no | `INFO` | Minimum log level for all sinks |
| `LOG_DIR` | no | `logs` | Directory for rotating file logs |
| `SQL_ECHO` | no | `false` | Echo SQLAlchemy SQL to logs (dev only) |
| `DB_CONNECT_TIMEOUT` | no | `5` | Seconds to wait for a PostgreSQL connection before failing |
| `TEST_DATABASE_URL` | no | — | Used by tests to run against real PostgreSQL instead of SQLite |
| `SHOPIFY_STORE` | no | `example-store` | Store subdomain (the `<store>` in `<store>.myshopify.com`) |
| `SHOPIFY_API_VERSION` | no | `2024-01` | Admin API version, `YYYY-MM` |
| `SHOPIFY_ACCESS_TOKEN` | no | — | Admin API token. Optional: without it the dry run still works and health reports `degraded` |
| `SHOPIFY_DRY_RUN` | no | `true` | Safety switch — when true no real Shopify request is made |

Shopify credentials are covered in detail by [docs/SHOPIFY_LIVE_SETUP.md](docs/SHOPIFY_LIVE_SETUP.md).
**Never commit a real token** — only `.env.example` is tracked.

`infra/.env.example` is a **separate** file consumed by docker-compose to provision the PostgreSQL
container (`POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` / `POSTGRES_PORT`); its values must
line up with `DATABASE_URL` in `backend/.env`.

---

## Core principles

- **Shopify is the only source of revenue truth** — ad platforms provide spend/performance only.
- **KPIs are never stored; they are always computed** from analytics fact tables.
- **Raw data is immutable** — ingestion only INSERTs/UPSERTs into `raw`; never UPDATE/DELETE.
- **Business logic lives in exactly one layer** — the API and the weekly report both call it.
- **Connectors never touch models directly** — they go through the repository layer.
- **No global state** — settings are a cached factory; the engine/session pool lives on the FastAPI
  application instance (`app.state`).

---

## First Shopify Connection

When preparing for the first live connection to a Shopify store, do NOT execute immediately. Instead, follow the rigorous verification process outlined in our documentation.

See [docs/SHOPIFY_LIVE_SETUP.md](docs/SHOPIFY_LIVE_SETUP.md) for how to securely configure your `.env` and authenticate the integration.
Follow the steps in [docs/SHOPIFY_CHECKLIST.md](docs/SHOPIFY_CHECKLIST.md) to ensure all tests, linters, and verification checks pass before connecting.
