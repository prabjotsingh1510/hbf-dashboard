# Roadmap

The platform is built in vertical, incremental milestones. Each one is production code; later
milestones only build on what's below them. This document tracks what's done and what's next. The
design behind it all is [`ARCHITECTURE.md`](ARCHITECTURE.md); the "why" behind key choices is in
[`DECISIONS.md`](DECISIONS.md).

**Legend:** ✅ complete · 🚧 in progress · ⬜ planned

---

## Overview

| Phase | Milestone | Status |
|---|---|---|
| Foundation | 1. Architecture & data model | ✅ |
| Foundation | 2. Backend foundation | ✅ |
| Foundation | 3. Database layer | ✅ |
| Foundation | 4. Data access & ingestion framework | ✅ |
| Foundation | 5. Integration SDK | ✅ |
| Ingestion | 5A. Shopify infrastructure (config → dry run) | ✅ |
| Ingestion | 5A.5. Shopify verification (CLIs, live-setup, checklist) | ✅ |
| Ingestion | 5B. Shopify **orders** streaming pipeline | ✅ |
| Ingestion | 5.1. Release stabilization (`v0.5.0`) | ✅ |
| Ingestion | 5C. Shopify **product catalog** (products · collections · inventory) | ✅ |
| Ingestion | 5D. Shopify **completion** — customers · refunds · transactions · connector · sync CLI | ✅ |
| Ingestion | 5E. Scheduling + admin sync-status surface | ⬜ |
| Analytics | 6A. Business logic foundation — KPI engine architecture | ✅ |
| Analytics | 6B. First real calculators (revenue · orders · refunds · AOV · customers) | ⬜ next |
| Ingestion | 6. **Meta Ads** connector | ⬜ |
| Ingestion | 7. **Google Ads** connector | ⬜ |
| Ingestion | (future) Amazon · Blinkit · FirstCry connectors; Shopflo/BIK uploaders | ⬜ |
| Analytics | 8. Business logic — transforms + KPI engine | ⬜ |
| Delivery | 9. Dashboard APIs | ⬜ |
| Delivery | 10. React dashboard | ⬜ |
| Delivery | 11. Executive HTML reports | ⬜ |

---

## Completed

### 1. Architecture & data model ✅
Full system blueprint, folder structure, PostgreSQL data model, KPI catalogue, design decisions.
Source of truth: `ARCHITECTURE.md` (v1.2).

### 2. Backend foundation ✅
FastAPI app (`create_app` + lifespan), Pydantic-Settings config from `.env`, Loguru logging,
SQLAlchemy 2.x session management, dependency injection, `/` and `/health` endpoints, standard error
envelope, Alembic wiring. No models yet.

### 3. Database layer ✅
31 SQLAlchemy 2.x models across four schemas (`raw` 17 · `ref` 7 · `analytics` 4 · `system` 3),
reusable mixins, native PostgreSQL enums, and the initial Alembic migration —
`upgrade → downgrade → upgrade` verified on PostgreSQL 17. No KPI tables.

### 4. Data access & ingestion framework ✅
Reusable, connector-agnostic layer: DTOs (Pydantic v2), `BaseMapper`, `BaseRepository`/
`GenericRepository` + the PostgreSQL UPSERT framework, `TransactionManager`, and the ingestion
abstractions (`BaseConnector`, `BaseIngestionJob`, `SyncStatistics`/`SyncResult`/`SyncSummary`,
`SyncHistoryRecorder`). Docs: `DATA_ACCESS_LAYER.md`, `CONNECTOR_GUIDE.md`.

### 5. Integration SDK ✅
Reusable HTTP client shared by every connector: auth, retry with backoff + jitter, rate limiting,
pagination strategies, request metrics. Doc: `INTEGRATION_SDK.md`.

### 5A. Shopify infrastructure ✅
Config, auth, REST client, endpoint registry, cursor paginator, retry policy, response validator,
metrics, health, and a dry run over bundled mock payloads — no credentials, no live requests.
67 tests. Doc: `SHOPIFY_INFRASTRUCTURE.md`.

### 5A.5. Shopify verification ✅
Verification + dry-run CLIs, `SHOPIFY_LIVE_SETUP.md` (credentials/`.env`), and `SHOPIFY_CHECKLIST.md`
(pre-flight gate before the first live sync).

### 5B. Shopify orders streaming pipeline ✅
`ShopifyStreamingJob` — an additive extension of the frozen `BaseIngestionJob` (ADR-021) providing
streaming execution, per-page transactions, durable checkpoints in `system.source_sync_state`, resume,
and metrics aggregation — plus `ShopifyOrdersJob`, which fans one order payload into five raw tables.
28 tests (PostgreSQL-gated). **First data to reach the raw layer.**

### 5.1. Release stabilization — `v0.5.0` ✅
Lint/type/test/migration gate green, documentation reconciled against reality, release notes and
project snapshot under `docs/releases/`. No new functionality. Fixed two latent defects found by
running the real code against a live database: `bulk_upsert` returning `-1` (see ADR-021 notes and
`docs/releases/v0.5.0.md`) and the app reporting version `0.1.0`.

### 5D. Shopify completion ✅
`ShopifyCustomersJob` (authoritative — fills in the stubs orders leave), plus `ShopifyRefundsJob` and
`ShopifyTransactionsJob` built on **`ShopifyPerOrderJob`**, a further extension of `ShopifyStreamingJob`
for the entities Shopify only serves at `/orders/{id}/…`. `ShopifyConnector` runs all seven jobs in
dependency order (orders first — refunds/transactions carry NOT NULL FKs to it), and
`scripts/shopify_sync.py` provides health / dry-run / limited / historical / resume. No schema change.

### 5C. Shopify product catalog ✅
`ShopifyProductsJob`, `ShopifyCollectionsJob`, and `ShopifyInventoryJob` — each a `ShopifyStreamingJob`
(ADR-021), inheriting per-page transactions, checkpoints, resume, retry, and metrics rather than
reimplementing them. Into `raw_shopify_products` / `raw_shopify_collections` /
`raw_shopify_inventory_levels`. Inventory is a dated snapshot (ADR-022) and resolves store locations
first, because Shopify will not serve `inventory_levels` without a location filter. No schema change.

---

## Remaining

### 5E. Scheduling + admin sync-status surface ⬜ (next)
Shopify ingestion is complete and driven by `scripts/shopify_sync.py`. What remains is operational:
- Register the connector on the `core/scheduler.py` seam so syncs run unattended.
- Expose `GET /api/v1/sync/status` from `system.etl_runs` / `system.source_sync_state` (admin).
- **Smart collections** — 5C/5D ingest `custom_collections`; `collection_type` already distinguishes
  the two, so this is a sibling `ShopifyStreamingJob` over `smart_collections.json`.
- `ShopifyOrchestrator.run_full` / `run_incremental` / `resume` remain reserved: `ShopifyConnector`
  plus the CLI now cover those paths, so the orchestrator is either wired to them or retired.

### 6. Meta Ads connector ⬜
Meta campaigns + daily insights into `raw_meta_*`. Spend/clicks/impressions and the `actions[]` array
captured; platform-reported conversions stored for diagnostics only (never revenue).

### 7. Google Ads connector ⬜
Google campaigns + daily insights into `raw_google_*`, mirroring the Meta shape.

### (future) Additional sources ⬜
Amazon SP-API, Blinkit, FirstCry connectors (new revenue-bearing channels via `dim`/`ref` extension,
no schema redesign); manual Shopflo/BIK export uploaders. The placeholder raw tables already exist.

### 6A. Business logic foundation ✅
The KPI engine's architecture, with no formulas in it: `BusinessContext` (immutable, data passed in),
`BaseCalculator`, `CalculatorRegistry` (identity + dependency graph + cycle detection),
`BusinessLogicEngine` (derived execution order, per-run cache, failure isolation, metrics), plus the
shared money/date/ratio/growth primitives that make `ARCHITECTURE.md §5`'s additive-vs-ratio rule hard
to break. Doc: `BUSINESS_LOGIC_ARCHITECTURE.md`. No ingestion, database, or schema changes.

### 6B. First real calculators ⬜ (next)
Revenue · orders · refunds · AOV · customers, written against the 6A framework — the first KPIs to
land in the (currently empty) `app/business_logic/calculators/` packages.

### 8. Business logic — transforms + KPI engine ⬜
- **Transforms:** clean raw → `analytics` facts (cancelled/refunded/fraud/voided classification,
  currency/unit normalization, cross-platform id mapping). **Still outstanding** — the KPI engine reads
  `analytics` facts, and nothing populates them yet.
- **KPI engine:** architecture done in 6A; formulas land in 6B and after. **Computed on demand, never
  stored.** Fills in `kpi_definitions.md`.

### 9. Dashboard APIs ⬜
Thin, versioned `/api/v1/*` REST endpoints that call the business-logic layer and serialize the
result — no formula in a route handler.

### 10. React dashboard ⬜
Next.js/React app: CEO/Executive Summary, Marketing, Finance, Products, Operations, Customer
Analytics. Consumes the API only.

### 11. Executive HTML reports ⬜
Scheduled weekly job that calls the **same** business-logic modules in-process and renders Jinja2
templates to static HTML — the report and the dashboard are two renderings of one calculation layer.
Distribution (email/Slack) is a later, decoupled step.

---

## Guiding invariants (hold across every milestone)

- Revenue only ever originates from **Shopify**.
- **KPIs are computed, never stored.**
- The **raw layer is immutable** (INSERT/UPSERT only).
- **One business-logic layer** feeds both the API and the reports.
- **Connectors never touch models directly** — always via the repository layer.
