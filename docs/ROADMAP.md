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
| Ingestion | 5. External service layer — **Shopify** connector | ⬜ next |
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

---

## Remaining

### 5. External service layer — Shopify connector ⬜ (next)
The first real connector and the template for the rest. Following `CONNECTOR_GUIDE.md`:
- Shopify HTTP client (Admin API + ShopifyQL): auth, pagination, rate limits, retries.
- Finalized Shopify DTOs; mappers to the `raw_shopify_*` models; typed repositories.
- Ingestion jobs (orders, line items, products, customers, refunds, transactions, inventory,
  collections) that **INSERT/UPSERT into the raw layer only**, with automatic sync history.
- **Scope:** raw ingestion only — no cleaning, no KPIs. Revenue source of truth starts here.

### 6. Meta Ads connector ⬜
Meta campaigns + daily insights into `raw_meta_*`. Spend/clicks/impressions and the `actions[]` array
captured; platform-reported conversions stored for diagnostics only (never revenue).

### 7. Google Ads connector ⬜
Google campaigns + daily insights into `raw_google_*`, mirroring the Meta shape.

### (future) Additional sources ⬜
Amazon SP-API, Blinkit, FirstCry connectors (new revenue-bearing channels via `dim`/`ref` extension,
no schema redesign); manual Shopflo/BIK export uploaders. The placeholder raw tables already exist.

### 8. Business logic — transforms + KPI engine ⬜
- **Transforms:** clean raw → `analytics` facts (cancelled/refunded/fraud/voided classification,
  currency/unit normalization, cross-platform id mapping).
- **KPI engine:** the single source of truth for every KPI (revenue, orders, AOV, ROAS, **blended
  ROAS**, customers, marketing, products…), **computed on demand, never stored**. Fills in
  `kpi_definitions.md`.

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
