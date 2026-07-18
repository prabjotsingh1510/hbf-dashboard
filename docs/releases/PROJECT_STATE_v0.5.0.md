# Project State — v0.5.0

**Point-in-time snapshot, 2026-07-15.** Frozen at release; not maintained afterwards.

> **What this is.** A snapshot of the whole platform at `v0.5.0`, so a reader (or a new session) can
> get oriented without reconstructing it from eight documents.
>
> **What this is not.** It is *not* a source of truth and not a substitute for
> [ARCHITECTURE.md](../ARCHITECTURE.md), which remains authoritative for the design. Where this file
> and the live documents disagree, **the live documents win** — this one is deliberately stale, pinned
> to the release. For the release's own changes see [v0.5.0.md](v0.5.0.md).

| | |
|---|---|
| Release | `v0.5.0` |
| Alembic head | `2d097b0a16af` |
| Architecture doc | v1.3 |
| ADRs | 001–021 |
| Schema | 32 tables, **frozen** |
| Tests | 204 passing (PostgreSQL) · 168 + 36 skipped (SQLite) |

---

## 1. Project status

An internal analytics and executive reporting platform for Dabble, modelled on the Halfbutfull (HBF)
reporting system. It pulls from Shopify, Meta Ads, and Google Ads into PostgreSQL, computes KPIs, and
serves both a React dashboard and a weekly HTML executive report from **one** calculation layer.

At v0.5.0 the pipeline is built from the source API down to the immutable raw layer, for one entity
(Shopify orders). Everything above raw — transforms, KPIs, API, dashboard, reports — is scaffolding.

```
Data Sources     Shopify ✅(orders)  ·  Meta ⬜  ·  Google ⬜  ·  Amazon/Blinkit/FirstCry ⬜
      ↓
Ingestion        client → DTO → mapper → repository → transaction manager        ✅ framework + Shopify orders
      ↓
PostgreSQL       raw (immutable) → ref → analytics                               ✅ 32 tables
      ↓
Business Logic   KPIs computed on demand, never stored                           ⬜ scaffold
      ↓
API + Reports    one calculation layer, two consumers                            ⬜ scaffold
      ↓
Dashboard + Weekly HTML Report                                                    ⬜ not started
```

**Governing rules** (hold across every milestone):
Shopify is the only source of revenue truth · KPIs are computed, never stored · the raw layer is
immutable · one business-logic layer feeds both the API and the reports · connectors reach the
database only through repositories.

## 2. Completed milestones

| # | Milestone | Delivered |
|---|---|---|
| 1 | Architecture | System blueprint, data model, KPI catalogue, ADRs (`ARCHITECTURE.md` v1.3) |
| 2 | Backend Foundation | FastAPI (`create_app` + lifespan), Pydantic Settings, Loguru, DI, `/` `/health` `/ready` `/version`, error envelope, Alembic wiring |
| 3 | Database Layer | SQLAlchemy 2.x models across four schemas, mixins, native PG enums, initial migration |
| 4 | Data Access & Ingestion Framework | DTOs · `BaseMapper` · `BaseRepository`/`GenericRepository` + UPSERT framework · `TransactionManager` · `BaseConnector`/`BaseIngestionJob` · `SyncHistoryRecorder` |
| 5 | Integration SDK | Reusable HTTP client: auth · retry (backoff + jitter) · rate limit · pagination · metrics |
| 5A | Shopify Infrastructure | Config · auth · client · endpoints · paginator · retry · validator · metrics · health · dry run (67 tests) |
| 5A.5 | Shopify Verification | Verification + dry-run CLIs, live-setup guide, pre-flight checklist |
| 5B | Shopify Orders Streaming | `ShopifyStreamingJob` + `ShopifyOrdersJob` + `CheckpointStore` + `source_sync_state` (28 tests) |
| 5.1 | Release Stabilization | Gate green, docs reconciled, release notes + this snapshot |
| — | Project Hardening | Dev scripts, config/startup validation, health/ready/version, logging |

## 3. Database schema

32 tables across four schemas. **Frozen** — changes require explicit approval.

**`raw` (17)** — verbatim, append-only, INSERT/UPSERT by external id only; every row keeps
`source_payload` (JSONB) for replay.

> `raw_shopify_orders` · `raw_shopify_line_items` · `raw_shopify_products` · `raw_shopify_customers` ·
> `raw_shopify_refunds` · `raw_shopify_transactions` · `raw_shopify_inventory_levels` ·
> `raw_shopify_collections` · `raw_meta_campaigns` · `raw_meta_insights_daily` ·
> `raw_google_campaigns` · `raw_google_insights_daily` · `raw_amazon` · `raw_blinkit` ·
> `raw_firstcry` · `raw_manual_shopflo` · `raw_manual_bik`

**`ref` (7)** — dimensions/config
> `marketplace` · `marketplace_mapping` · `campaign_mapping` · `brand` · `product_category` ·
> `currency` · `country`

**`analytics` (4)** — cleaned facts, **no KPI tables**
> `fact_orders` · `fact_products` · `fact_customers` · `fact_marketing`

**`system` (4)** — operational bookkeeping (may be updated/pruned; ADR-003 constrains `raw`, not this)
> `etl_runs` · `api_sync_logs` · `report_history` · `source_sync_state` *(new in 5B)*

Conventions: surrogate BIGINT identity PK everywhere, external ids in their own columns with a unique
index (ADR-002) · native PG enums for `order_status` / `sync_status` / `ad_platform` · deterministic
constraint naming (`pk_`/`fk_`/`uq_`/`ix_`/`ck_`) · psycopg v3.

**Which tables carry data today:** only `raw_shopify_*` (via `ShopifyOrdersJob`) and `system.etl_runs`
/ `system.source_sync_state`. `ref`, `analytics`, and the Meta/Google/marketplace raw tables exist but
are unpopulated.

## 4. Folder structure

```
hbf-dashboards/
├── backend/
│   ├── app/
│   │   ├── main.py · exceptions.py
│   │   ├── core/            config · logging · constants · scheduler seam · HTTP handlers
│   │   ├── db/              base · engine · session · database · enums · mixins
│   │   │   ├── models/      raw(17) · reference(7) · analytics(4) · system(4)
│   │   │   └── migrations/  f5b53fa0c1af (initial) · 2d097b0a16af (source_sync_state)
│   │   ├── dto/             BaseDTO + Shopify DTOs
│   │   ├── mappers/         BaseMapper + Shopify order fan-out mapper
│   │   ├── repositories/    base · generic · upsert · pagination
│   │   ├── transactions/    manager
│   │   ├── ingestion/       [FRAMEWORK FROZEN] base_job · base_connector · config · results · sync_history
│   │   │   ├── checkpoint.py    CheckpointStore → system.source_sync_state
│   │   │   ├── shopify/         streaming_job · orders_job · config
│   │   │   └── meta/ · google_ads/ · manual/        (scaffold)
│   │   ├── integrations/    SDK: base · auth · http · retry · ratelimit · pagination · metrics · utils
│   │   │   └── shopify/     config · auth · client · endpoints · paginator · retry · validator
│   │   │                    · metrics · health · dry_run · orchestrator · verify · exceptions · mock/
│   │   ├── api/             deps · system
│   │   ├── schemas/
│   │   ├── services/        (unused pre-SDK scaffold — clients live in integrations/)
│   │   ├── transform/ · business_logic/ · reports/ · snapshots/     (scaffold)
│   ├── tests/               api · dto · mappers · repositories · transactions · integrations · ingestion
│   ├── scripts/             setup · run · test · lint · typecheck · migrate · shopify_dry_run
│   └── alembic.ini · pyproject.toml · .env.example
├── infra/                   docker-compose.yml + .env.example
├── docs/                    ARCHITECTURE · DECISIONS · ROADMAP · CONNECTOR_GUIDE · DATA_ACCESS_LAYER
│   │                        · INTEGRATION_SDK · SHOPIFY_* · LOCAL_DEVELOPMENT · kpi_definitions
│   └── releases/            v0.5.0.md · PROJECT_STATE_v0.5.0.md
├── frontend/                (empty — later milestone)
└── README.md
```

Every folder under `app/` maps to one stage of the pipeline in `ARCHITECTURE.md §1.1`.

## 5. Architecture summary

**Shape:** modular monolith (ADR-010) — one Python/FastAPI backend, one PostgreSQL database, one React
frontend. Synchronous SQLAlchemy (ADR-012). No module-level global state; engine/session live on
`app.state` (ADR-013).

**The three rules everything derives from:**
1. **Shopify is the only revenue truth** (ADR-001). Ad platforms give spend/performance only; their
   reported conversions are stored for diagnostics and never enter a revenue figure.
2. **One calculation, two consumers.** Business logic sits *below* both the API and the report
   generator; the weekly report calls it in-process, never over HTTP, so the two cannot diverge.
3. **Raw is immutable, derived is disposable** (ADR-003). Fix a KPI by re-running a transform against
   untouched raw data, never by re-pulling from the source.

A fourth follows: **KPIs are never stored** (ADR-004). If a read path gets hot, the remedy is a
*derived* materialized view, not a hand-maintained KPI table.

**Ingestion layering** — each layer is forbidden from knowing the next: client (auth/paging/rate
limits → raw dicts) → DTO (validate/type) → mapper (field→column only) → repository (the only code
touching models; flushes, never commits) → transaction manager (owns commit) → raw tables → automatic
sync history.

**Streaming (ADR-021)** — `BaseIngestionJob` (frozen, batch) is extended, never modified:

```
BaseIngestionJob → ShopifyStreamingJob → ShopifyOrdersJob
```

The checkpoint is written inside the page's own transaction, so the resume point can never point past
committed data. Resume replays the interrupted page, which is safe because raw is UPSERT-by-external-id.

**Two hard-won rules to preserve** (from the existing Meta dashboard build):
- Additive metrics are summed from the finest grain; **ratio metrics are always derived from summed
  totals, never averaged** across sub-periods.
- Meta/Google must be pulled at **both daily and period grain** — summing daily-attribution rows drifts
  from the platform's own period totals. (`*_insights_period` deferred, ADR-018; intent stands.)

**ADR index:** 001 revenue truth · 002 BIGINT PKs · 003 raw immutable · 004 KPIs computed · 005 DTOs ·
006 repositories · 007 mappers · 008 transactions · 009 framework-agnostic exceptions · 010 monolith ·
011 Python/React · 012 sync SQLAlchemy · 013 no globals · 014 four schemas · 015 enums vs ref tables ·
016 mixins · 017 psycopg v3 + naming · 018 lean curated models · 019 one file per module ·
020 config/logging/errors · **021 streaming extension + `source_sync_state`**.

## 6. Current limitations

**Functional**
- Only Shopify **orders** is implemented. Products, customers, inventory, collections are not.
- No `ShopifyConnector`; orchestrator `run_full`/`run_incremental`/`resume` reserved. No scheduling.
  A sync is driven by constructing `ShopifyOrdersJob` directly.
- The order mapper's transactions branch is inert (Shopify serves them from a per-order endpoint).
- Customers arriving via orders are stubs, inserted DO NOTHING so they cannot clobber full records.
- Stale Shopify `page_info` cursors on a late resume surface as a FAILED run, not a graceful restart.

**Accuracy / observability**
- `SyncStatistics.inserted` counts inserts+updates together under `DO UPDATE` (PostgreSQL returns every
  affected row without saying which were new), so `updated` stays `0`; `etl_runs.rows_written` is
  correct. Under `DO NOTHING` the count is exact. (`bulk_upsert` previously returned `-1` per batch —
  fixed in 5.1, see [v0.5.0.md](v0.5.0.md#bug-fixes).)
- `api_sync_logs` is not written by the streaming job.
- No concurrency guard on `source_sync_state` beyond its unique constraint (single-scheduler assumption).

**Project**
- 28 tests are PostgreSQL-gated and skip on the default SQLite suite; use `TEST_DATABASE_URL`.
- `app/services/` is an unused pre-SDK scaffold, retained under the folder freeze.
- Mixed line endings, no `.gitattributes`.
- Nothing has been run against a live Shopify store; all verification is against mock payloads.

## 7. Next milestones

| # | Milestone | Notes |
|---|---|---|
| **5C** | Remaining Shopify entities + connector/orchestrator | Each entity subclasses `ShopifyStreamingJob`; add `ShopifyConnector`, implement orchestrator methods, wire scheduling |
| 6 | Meta Ads connector | `BaseIngestionJob` directly (batch); daily **and** period pulls |
| 7 | Google Ads connector | Mirrors Meta |
| — | Amazon · Blinkit · FirstCry · Shopflo/BIK | Placeholder raw tables already exist |
| 8 | Business logic — transforms + KPI engine | raw → analytics facts; fills `kpi_definitions.md` |
| 9 | Dashboard APIs | Thin `/api/v1/*`; no formula in a route handler |
| 10 | React dashboard | Consumes the API only |
| 11 | Executive HTML reports | Same business-logic modules, in-process |

**Constraints carried forward:** architecture frozen · schema frozen (32 tables) · additive extension
only · no redesigns · no folder renames.
