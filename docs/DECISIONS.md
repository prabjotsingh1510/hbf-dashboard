# Architecture Decision Record

A running log of the significant, cross-cutting decisions for the Dabble Analytics platform. Each
entry states the decision, why it was made, and its consequence. The authoritative design lives in
[`ARCHITECTURE.md`](ARCHITECTURE.md); this file explains *why* the important choices are what they are.

---

## ADR-001 — Revenue truth is Shopify only

**Decision.** Every revenue KPI is computed from cleaned Shopify order data. Advertising platforms
(Meta, Google) provide spend and performance only; their reported purchase/conversion values are
stored for diagnostics but **never** written into a revenue figure.

**Why.** Ad platforms over-report conversions (attribution windows, view-through, cross-platform
double counting). One trustworthy source of revenue keeps every downstream number defensible.

**Consequence.** `fact_marketing.conversions_reported` exists but is explicitly non-revenue; blended
ROAS = clean Shopify revenue ÷ total ad spend. When a second revenue-bearing marketplace is onboarded,
this ADR is revisited (revenue becomes "Shopify + that marketplace's own order data", still never
ad-platform-reported).

## ADR-002 — Surrogate BIGINT primary keys, never UUID

**Decision.** Every table has a surrogate `BIGINT` identity primary key. External platform ids
(`shopify_order_id`, `meta_campaign_id`, …) are stored in their own columns and are never the PK.

**Why.** This is an internal analytics system: BIGINT gives faster joins, smaller indexes, simpler
SQL, and easier debugging than UUIDs. Keeping external ids separate lets one canonical row map to
several platforms and survives an external id changing type or format.

**Consequence.** Foreign keys reference internal BIGINT ids; external ids get their own unique index
for lookup/upsert. (Test models use a `with_variant(Integer, "sqlite")` shim purely so the generic
data-access tests can run on SQLite; production is BIGINT identity, verified on PostgreSQL.)

## ADR-003 — The raw layer is immutable

**Decision.** `raw.*` tables are append-only: ingestion INSERTs or UPSERTs by source id and never
UPDATEs or DELETEs historical rows. Each raw row also keeps the verbatim `source_payload` (JSONB).

**Why.** An exact, replayable copy of every source payload means a bug in a downstream calculation is
fixed by re-running a transform against untouched raw data — never by re-pulling from the source.

**Consequence.** The UPSERT framework and repositories are the sanctioned write path; raw FKs use
`ON DELETE RESTRICT` to reinforce "never deleted". Point-in-time state that the source mutates
(inventory, campaign status) is captured as append-only snapshots.

## ADR-004 — KPIs are calculated, never stored

**Decision.** There is no KPI table. Every KPI is computed on demand from the `analytics` fact tables
by the business-logic layer.

**Why.** A stored KPI is a second place a number can live, and therefore a way for the dashboard and a
report to disagree; it also must be re-synced on every raw reprocess. One calculation path guarantees
consistency.

**Consequence.** The dashboard API and the weekly report both call the same business-logic modules.
If a read path ever gets genuinely hot, the remedy is a *derived* materialized view (still generated
from facts), not a hand-maintained KPI table.

## ADR-005 — DTO layer at the ingestion boundary

**Decision.** External payloads are parsed into Pydantic v2 DTOs before anything else. DTOs validate,
(de)serialize, and are the typed boundary between an API and our models.

**Why.** Validation happens once, at the edge; the rest of the pipeline works with typed objects, not
raw dicts. `extra="ignore"` absorbs additive API changes without breaking ingestion.

**Consequence.** DTOs never touch the database and hold no business logic; models never leave the
persistence layer as DTOs.

## ADR-006 — Repository pattern; models are never accessed directly by connectors

**Decision.** All data access goes through `BaseRepository` / `GenericRepository`. Connectors and
services never issue SQLAlchemy queries themselves.

**Why.** Centralizing CRUD, bulk, upsert, and query logic means each connector is tiny and consistent,
and the persistence strategy can evolve in one place over a five-year lifetime.

**Consequence.** Repositories flush but do not commit (the transaction manager owns commit), so an
ingestion batch is atomic. The reusable UPSERT framework (composite keys, conflict resolution,
batching) lives here.

## ADR-007 — Mapper layer owns DTO ↔ model translation

**Decision.** A `BaseMapper` per platform converts DTO ↔ model, with bulk mapping, per-item error
collection, a validation hook, and a "DTO → column-dict row" helper.

**Why.** The field→column translation is the one platform-specific bit; isolating it keeps DTOs,
models, and repositories all generic and reusable. Error collection lets a large sync report the rows
that failed without aborting the whole batch.

**Consequence.** `to_rows` reuses `to_model`, so mapping logic is never duplicated between the ORM and
bulk paths.

## ADR-008 — Transaction manager owns commit/rollback

**Decision.** `TransactionManager` wraps a session and provides context-managed transactions,
SAVEPOINT-based nesting, explicit commit/rollback, and a retry hook.

**Why.** Repositories staying commit-free requires a single owner of transaction boundaries so an
ingestion unit of work is atomic and transient failures can be retried in one place.

**Consequence.** Ingestion jobs run `fetch → persist` inside `tm.begin()`; sync-history writes commit
separately so a failed data write still records an accurate `FAILED` run.

## ADR-009 — Data-access exceptions are framework-agnostic

**Decision.** The data-access/ingestion exception hierarchy (`app/exceptions.py`) subclasses plain
`Exception`, separate from the FastAPI-coupled `app/core/exceptions.py`.

**Why.** The data layer must run in non-web contexts (cron/CLI ingestion, tests) without importing a
web framework.

**Consequence.** If a data-access error ever reaches an HTTP request, the catch-all handler still
renders it as a 500 error envelope — integration without coupling.

## ADR-010 — Modular monolith, not microservices

**Decision.** One backend codebase with clearly separated internal modules (ingestion / data access /
business logic / API / reports), one PostgreSQL database, one frontend app.

**Why.** At Dabble's scale (single company, a handful of ad accounts, one Shopify store today),
microservices add operational overhead with no benefit.

**Consequence.** Modules are split by pipeline stage, not deployed separately. Revisit only if one
module (e.g. ingestion) needs independent scaling or deploy cadence.

## ADR-011 — Python/FastAPI backend, Next.js/React frontend

**Decision.** Data-engineering-heavy work (ingestion, transforms, KPIs) is Python (FastAPI,
SQLAlchemy); the dashboard is Next.js/React.

**Why.** Python's data ecosystem fits the backend; React matches the existing Meta-Ads dashboard so
components/patterns can be shared. Confirmed by the user driving Milestones 2–4 in Python.

**Consequence.** The frontend consumes the backend API only and never touches the database or source
platforms directly.

## ADR-012 — Synchronous SQLAlchemy

**Decision.** The persistence layer is synchronous (`Session`, `sessionmaker`), not async.

**Why.** Workloads are batch ingestion and straightforward queries; sync keeps Alembic, sessions, and
the transaction manager simple. FastAPI runs sync path operations in a threadpool, so blocking DB I/O
does not stall the event loop.

**Consequence.** Endpoints that touch the DB are defined with `def` (threadpool), not `async def`.

## ADR-013 — No module-level global state

**Decision.** The engine/session factory live on the FastAPI application instance (`app.state.db`),
created in the `lifespan` handler; settings come from a cached factory (`get_settings`).

**Why.** Global mutable state is hard to test and reason about. Tying the connection pool's lifecycle
to the app instance makes it overridable in tests and cleanly disposed on shutdown.

**Consequence.** Dependencies read `request.app.state`; there is no module-level engine. Repositories
and the transaction manager receive a `Session` by constructor injection.

## ADR-014 — Four PostgreSQL schemas

**Decision.** `raw` (verbatim, append-only), `ref` (dimensions/config), `analytics` (cleaned facts),
`system` (ETL/report bookkeeping).

**Why.** The schema boundary matches the pipeline stages and makes access rules obvious (dashboards
read `analytics`, never `raw`). The migration creates the schemas before any object in them.

**Consequence.** Every model sets its schema in `__table_args__`; downgrade is `DROP SCHEMA … CASCADE`.

## ADR-015 — Native PG enums for status/platform; reference tables for marketplace/currency

**Decision.** `order_status`, `sync_status`, and `ad_platform` are native PostgreSQL ENUM types.
`marketplace` and `currency` are reference **tables** (FK-joined), not enums.

**Why.** Small, fixed, code-controlled value sets on our own tables are best as typed enum columns.
Marketplaces/currencies carry attributes, are extended at runtime, and are FK targets — a table is the
right home (avoids two sources of truth). Raw campaign status is kept as verbatim text for fidelity.

**Consequence.** `MarketplaceSlug`/`CurrencyCode`/`CampaignStatus` exist as code-level enums for seeds
and constants, not as DB column types.

## ADR-016 — Reusable mixins, scoped by purpose

**Decision.** `TimestampMixin` (all tables), `AuditMixin` (`created_by`/`updated_by`, only
human-maintained reference tables), `SoftDeleteMixin` (`deleted_at`, only FK-target reference
dimensions), `IntegerPrimaryKeyMixin` (BIGINT identity).

**Why.** DRY, and each mixin is applied only where justified: machine-written raw/analytics tables get
timestamps only; audit is for rows people edit; soft delete protects historical facts from orphaning
when a dimension is retired.

**Consequence.** Raw is never deleted; analytics is rebuilt wholesale — neither needs audit or soft
delete.

## ADR-017 — psycopg v3 driver and deterministic constraint naming

**Decision.** Use the psycopg v3 driver (`postgresql+psycopg://`) and a `MetaData` naming convention
(`pk_`, `fk_`, `uq_`, `ix_`, `ck_`).

**Why.** psycopg 3 is the modern, actively maintained driver. Deterministic constraint names keep
Alembic autogenerate stable across machines and make migrations reviewable.

**Consequence.** Check-constraint names are given as short discriminators (the convention prefixes
`ck_<table>_`), and shared native enum types are created once in the migration (`create_type=False`
on the columns).

## ADR-018 — Lean, curated model set; code is authoritative over the draft schema

**Decision.** Each milestone implements an explicit, curated table/field set rather than the full
conceptual `ARCHITECTURE.md §3` draft. Where the two differ, the code wins and the difference is
recorded in `ARCHITECTURE.md §0.2` (v1.2).

**Why.** Build incrementally; avoid speculative tables. Nothing is redesigned silently — divergences
are documented.

**Consequence.** Deferred items (ad-set/ad grain, `*_insights_period`, product variants, ShopifyQL
aggregates, analytics line-item/cohort grain, `order_status_rules`, `cogs_reference`, `dim_date`) are
added in their own milestones with no schema redesign. The planned both-daily-and-period ad pulls
(to avoid attribution-window drift) remain the intended direction.

## ADR-019 — One file per model/module; optimize for maintainability

**Decision.** Single Responsibility everywhere — one file per model and per framework component —
even though it increases file count.

**Why.** This database + data-access layer is the permanent foundation, maintained for years by other
engineers. Clarity and locality beat terseness.

**Consequence.** ~31 model files, per-concern framework modules, and explicit `__init__` re-exports.
Do not consolidate files to reduce their number.

## ADR-020 — Config from `.env` (Pydantic Settings), Loguru logging, one error envelope

**Decision.** All configuration is loaded from the environment via Pydantic Settings (`DATABASE_URL`
required, nothing hardcoded). Logging is Loguru (console + rotating file, stdlib intercept). HTTP
errors use one `{"error": {type, message, detail}}` envelope via centralized handlers.

**Why.** Twelve-factor configuration, uniform structured logs, and a single predictable error shape
for API consumers.

**Consequence.** Secrets never live in code or the repo; `.env` is git-ignored (only `.env.example` is
tracked).

## ADR-021 — Streaming connectors extend the ingestion framework; they never modify it

**Decision.** `BaseIngestionJob` stays frozen. Shopify streams through `ShopifyStreamingJob`, an
additive subclass (`BaseIngestionJob` → `ShopifyStreamingJob` → `ShopifyOrdersJob`) that overrides
`execute` to process one page at a time. Its resume state lives in `system.source_sync_state`, the
table `ARCHITECTURE.md §3.4` reserved and ADR-018 deferred — now built rather than improvised.

**Why.** The base job materializes the whole `fetch()` iterator and wraps one transaction around the
entire persist. That is right for batch sources (a CSV upload, a day of Meta insights) and wrong for
Shopify, where a backfill is an unbounded cursor-paginated stream: the result set need not fit in
memory, and a failure on the last page would roll back every page before it. Changing the base to
suit Shopify would impose streaming's complexity on connectors that don't need it; subclassing keeps
both shapes first-class.

Durable checkpoints need a durable home. The alternatives considered were storing the cursor in
`etl_runs.error_message` or `api_sync_logs.message` — both put structured state in free-text
operational columns that must be parsed back out, and the former only records on failure.
`source_sync_state` was designed for exactly this ("last successful cursor/timestamp"), so building
it is completing the architecture, not extending it.

**Consequence.** Per-page transactions replace the base's single transaction, so an interrupted sync
keeps its committed pages and resumes from the stored cursor instead of restarting. The checkpoint is
written **inside the page's own transaction**, so the resume point can never point past data that was
actually committed. Resume replays the interrupted page, which is safe precisely because the raw layer
is UPSERT-by-external-id (ADR-003).

Two constraints this places on future streaming jobs: `fetch`/`persist` raise `NotImplementedError`
(the materialize-everything contract is what the class replaces — implement `process_page` instead),
and the job must own its session, because `TransactionManager.begin()` silently degrades to a
SAVEPOINT when a transaction is already open, which would quietly make per-page commits non-durable.
Meta and Google keep using `BaseIngestionJob` directly; `CheckpointStore` is deliberately
connector-agnostic (`(source, entity)` only) so they can adopt checkpointing without inheriting
anything Shopify-specific.

## ADR-022 — Mutable source state is captured as a dated snapshot, not a stream

**Decision.** Sources that report only their *current* state — inventory first, campaign state later —
are ingested as one row per entity per **day**, with the date stamped by the ingesting job rather than
read from the payload. For Shopify inventory the business key is
`(inventory_item_id, location_id, snapshot_date)`. Re-running on the same day UPSERTs that day's
reading; a new day accumulates a new row. Such jobs deliberately do **not** advance a watermark.

**Why.** Shopify's inventory API answers "how much is there now" and keeps no history, so a stream of
changes cannot be reconstructed after the fact — if we don't capture it, it is gone (this is the
"raw state that is otherwise unrecoverable" that `ARCHITECTURE.md §0.1` reserved `snapshots/` for). The
date has to come from us because the source does not supply one. And a watermark would actively break
it: filtering by `updated_at` would return only items that happened to change, leaving the day's
picture full of holes, when the whole point is a complete daily reading.

**Consequence.** Snapshot jobs read everything every run, which is a deliberate cost — inventory is
small, and a partial snapshot is worse than none. Re-running a day is safe and idempotent (ADR-003's
UPSERT-by-key still holds; the date is simply part of the key). The date is resolved **once per run**,
so a job's pages cannot straddle midnight; `ShopifyConnectorConfig.inventory_snapshot_date` pins it
explicitly for backfills and tests. A run *interrupted* before midnight and resumed after it will
still stamp a new date for the remaining pages — accepted rather than solved, because fixing it would
need a schema change to carry the date on the checkpoint.

Amazon and Blinkit inventory follow this same shape when they are onboarded; nothing about it is
Shopify-specific except the key columns.
