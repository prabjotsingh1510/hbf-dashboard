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
