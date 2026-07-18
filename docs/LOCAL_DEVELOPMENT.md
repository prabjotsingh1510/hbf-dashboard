# Local Development

Everything you need to run, test, and debug the backend locally. Commands are shown for **Windows
PowerShell** first (the primary dev environment) with macOS/Linux equivalents where they differ. All
backend commands are run from the `backend/` directory unless stated otherwise.

---

## 1. Python version

**Python 3.12+** (developed against 3.12.6). Check:

```powershell
py -3.12 --version        # Windows (py launcher)
python --version          # macOS/Linux
```

If `py -3.12` isn't found on Windows, install Python 3.12 from python.org and re-open the terminal.

## 2. Virtual environment

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

macOS/Linux:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
```

Your prompt should now be prefixed with `(.venv)`. Deactivate with `deactivate`.

> If PowerShell blocks activation with an execution-policy error, run
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then re-activate.

## 3. Installing dependencies

```powershell
pip install -e ".[dev]"     # runtime + dev tools (pytest, ruff, mypy)
```

Runtime only (no dev tools): `pip install -e .`. The project is defined in `backend/pyproject.toml`.

## 4. Environment variables

```powershell
Copy-Item .env.example .env      # macOS/Linux: cp .env.example .env
```

Edit `backend/.env` and set at least `DATABASE_URL`. Full variable list is in the
[README](../README.md#environment-variables). `DATABASE_URL` uses the psycopg v3 driver:

```
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/dabble_analytics
```

`.env` is git-ignored — never commit it.

## 5. Running PostgreSQL

You need a running PostgreSQL and a database for `DATABASE_URL` to point at. Pick one:

### Option A — docker-compose (recommended, self-contained)

```powershell
cd ..\infra
Copy-Item .env.example .env       # adjust credentials if you like
docker compose up -d              # starts postgres:16 on localhost:5432
cd ..\backend
```

The default `DATABASE_URL` in `backend/.env.example` already matches these credentials. Stop it later
with `docker compose down` (add `-v` to also delete the data volume).

### Option B — native PostgreSQL install

Install PostgreSQL (e.g. from EDB) — it ships with the `psql` CLI and **pgAdmin**. Then create the
database once:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\createdb.exe" -U postgres dabble_analytics
```

Point `DATABASE_URL` at it (with the `postgres` user's password). If a PostgreSQL service is already
running on port 5432, either reuse it or pick another port.

> You don't create schemas or tables by hand — Alembic does that (next step).

## 6. Running Alembic (database migrations)

From `backend/`, with `.env` configured and PostgreSQL running:

```powershell
alembic upgrade head        # create/upgrade all schemas + tables (raw, ref, analytics, system)
alembic current             # show the applied revision
alembic history             # list revisions
alembic downgrade base      # drop everything this project created (DROP SCHEMA … CASCADE)
```

After changing a model, generate and review a migration:

```powershell
alembic revision --autogenerate -m "describe the change"
```

Review the generated file under `app/db/migrations/versions/` before committing, then
`alembic upgrade head`. Alembic reads `DATABASE_URL` from `.env` (via app settings), not from
`alembic.ini`.

## 7. Running FastAPI

```powershell
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs (Swagger), http://127.0.0.1:8000/health (should report
`{"api":"healthy","database":"connected"}` once the DB is up).

## 8. Running tests

```powershell
pytest                       # full suite; in-memory SQLite by default
pytest -q                    # quieter
pytest tests/repositories    # a subset
pytest -k upsert -rs         # filter by name; -rs shows skip reasons
```

PostgreSQL-only tests (`INSERT ... ON CONFLICT`) are **skipped** on SQLite. To run everything against
real PostgreSQL, set `TEST_DATABASE_URL` to a **throwaway** database (never your dev DB):

```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:pass@localhost:5432/dabble_test"
pytest
Remove-Item Env:\TEST_DATABASE_URL
```

macOS/Linux: `TEST_DATABASE_URL=... pytest`.

## 9. Running ruff (lint)

```powershell
ruff check app tests         # report issues
ruff check app tests --fix   # auto-fix the safe ones (import order, etc.)
```

## 10. Running mypy (strict type check)

```powershell
mypy app                     # must be clean
```

Strict mode is configured in `pyproject.toml`; generated migrations are excluded.

## 10a. Running a Shopify sync

All Shopify ingestion goes through one CLI. Credentials come from `backend/.env`
(`SHOPIFY_STORE` / `SHOPIFY_ACCESS_TOKEN` / `SHOPIFY_API_VERSION`) — see
[SHOPIFY_LIVE_SETUP.md](SHOPIFY_LIVE_SETUP.md). Nothing is hardcoded and no token is ever printed.

```powershell
python scripts/shopify_sync.py --health          # config + DB; no API calls, no writes
python scripts/shopify_sync.py --dry-run         # probe every endpoint read-only; no writes
python scripts/shopify_sync.py --last-days 30    # limited sync (first real write)
python scripts/shopify_sync.py --since 2024-01-01
python scripts/shopify_sync.py --full            # historical backfill
python scripts/shopify_sync.py --resume          # continue from checkpoints
```

Useful flags: `--entities orders products` limits the run; `--max-pages 2` stops each job early for a
smoke test. Running the CLI with no mode prints help and exits `2` — it will never default to
backfilling a live store.

`.\scripts\shopify_validate.ps1` prints the full go-live sequence (health → dry-run → limited →
reconcile → historical), and runs one stage with `-Stage <name> -Execute`.

> Without a token, `--health` reports `degraded` and `--dry-run` / sync modes refuse and exit `1`.
> That is the expected "not ready" state, not a bug.

## 11. Common debugging steps

- **`/health` says `database: disconnected` (503).** The API is up but can't reach PostgreSQL. Check
  `DATABASE_URL`, that PostgreSQL is running, and that the port/credentials are right. Startup logs a
  warning with the reason.
- **`connection refused`.** PostgreSQL isn't listening on that host/port. Start it (docker-compose or
  the service) and confirm the port.
- **`password authentication failed`.** Wrong credentials in `DATABASE_URL`; align with your
  PostgreSQL user (or `infra/.env`).
- **See the SQL being run.** Set `SQL_ECHO=true` in `.env` and restart — SQLAlchemy statements are
  logged. Turn it off again afterwards (noisy).
- **Read the logs.** Console shows colorized logs in development; a rotating file log is written to
  `backend/logs/app.log`.
- **`ModuleNotFoundError: app`.** Run commands from `backend/` with the venv active, and ensure
  `pip install -e .` was run.
- **Migration `type "…" already exists`.** A native enum was created twice — the initial migration
  creates each enum once with `create_type=False` on the columns; follow that pattern for new enums.
- **A model change isn't detected by autogenerate.** Make sure the new model module is imported by its
  layer package `__init__` (which `app.db.models` re-exports and `env.py` imports).
- **Tests can't insert (SQLite).** Data-access tests use a portable test model; PostgreSQL-only paths
  are skipped on SQLite by design — use `TEST_DATABASE_URL` to exercise them.

## 12. Verifying schemas in pgAdmin

1. Open **pgAdmin** and connect to your server (host `localhost`, port `5432`, the `postgres` user).
2. In the browser tree: **Servers → (your server) → Databases → `dabble_analytics` → Schemas**. You
   should see `analytics`, `ref`, `raw`, and `system` (alongside the default `public`).
3. Expand a schema → **Tables** to see its tables (e.g. `raw` has 17, `ref` 7, `analytics` 4,
   `system` 4). Right-click a table → **View/Edit Data → All Rows** to inspect it.
4. Confirm the migration state: **`public` → Tables → `alembic_version`** holds the current revision
   id (right-click → View/Edit Data).
5. Run a quick count with the **Query Tool** (right-click the database → Query Tool):

   ```sql
   SELECT table_schema, count(*)
   FROM information_schema.tables
   WHERE table_schema IN ('raw','ref','analytics','system')
   GROUP BY table_schema
   ORDER BY table_schema;
   ```

   Expect `analytics=4`, `raw=17`, `ref=7`, `system=4` after `alembic upgrade head`.

> No pgAdmin? The bundled `psql` works too:
> `& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d dabble_analytics -c "\dn"` lists
> schemas, and `\dt raw.*` lists the raw tables.
