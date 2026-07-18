# Dabble Analytics & Executive Reporting System — Technical Design Document

**Status:** Draft v1.3 — architecture & data model (§0.2 records the Milestone-3 physical model; the v1.3 addendum records `system.source_sync_state`, added in Milestone 5B — see ADR-021)
**Scope:** Full system blueprint. Sections 1–12 are the conceptual design; §0.2 reconciles it with the tables actually built in the database layer.
**Inspired by:** Halfbutfull (HBF) reporting system (reverse-engineered from output reports only — no source access).

---

## 0. Design Philosophy

Three rules govern every decision in this document:

1. **Shopify is the only revenue truth.** Every KPI touching revenue is computed from cleaned Shopify order data. Ad platforms never write to a revenue field.
2. **One calculation, two consumers.** The dashboard and the weekly HTML report call the *same* business-logic layer. There is no separate "report math" — a report is just a scheduled, templated view of the same numbers the dashboard shows live.
3. **Raw data is immutable, derived data is disposable.** Anything in the `raw_*` tables is never mutated after ingestion (append/upsert by source ID only). Everything in `analytics_*` can be dropped and recomputed from raw at any time. This is what makes the system debuggable and re-runnable.

### 0.1 Revision notes (v1.1 — Milestone 2 refinements)

- **KPIs are never stored.** The previously-planned `fact_kpi_daily` rollup is removed; every KPI is computed on demand from the fact tables by the business-logic layer. (Updates §3.3, §9.5, §11.)
- **`ref.marketplace_mapping` added** — maps one internal product to its Shopify / Amazon / Blinkit / FirstCry product identifiers. (See §3.2.)
- **`ref.campaign_mapping` added** — maps many platform campaigns to one internal business campaign. (See §3.2.)
- **`snapshots/` package added** under `backend/app/` — append-only, point-in-time captures for inventory, campaign state, and daily revenue. These capture *raw state that is otherwise unrecoverable*, and are distinct from KPI storage. (See §2.)
- **Raw immutability reaffirmed** — ingestion only INSERTs/UPSERTs into `raw_*`; it never UPDATEs or DELETEs historical rows. (Reinforces rule 3 above; reflected in code comments and the README.)

### 0.2 Revision notes (v1.2 — Milestone 3 physical model)

Milestone 3 built the SQLAlchemy models + initial Alembic migration to an **explicit, curated table list** (a deliberately lean first cut). Where that list differs from the conceptual tables in §3, **the code is authoritative for what exists today**; the deferred items below remain the intended direction and are added in their own milestones. This is recorded here rather than silently changing §3.

> **v1.3 addendum (Milestone 5B).** `system.source_sync_state` — listed as deferred below since v1.2 —
> is now built (32 tables; `system` has 4). It is the durable home for a streaming connector's resume
> cursor and incremental watermark, exactly as §3.4 sketched it. Keyed `(source, entity)` rather than
> §3.4's `source_name`, to match the identity `etl_runs` already records as `(source, run_type)` and to
> honour ADR-002 (surrogate BIGINT PK; the business key gets its own unique index). See ADR-021.

**Implemented (32 tables across schemas `raw` / `ref` / `analytics` / `system`):**
- **raw (17):** shopify — orders, line_items, products, customers, refunds, transactions, inventory_levels, collections · meta — campaigns, insights_daily · google — campaigns, insights_daily · placeholders — amazon, blinkit, firstcry, manual_shopflo, manual_bik.
- **ref (7):** marketplace, marketplace_mapping, campaign_mapping, brand, product_category, currency, country.
- **analytics (4):** fact_orders, fact_products, fact_customers, fact_marketing.
- **system (4):** etl_runs, api_sync_logs, report_history, source_sync_state *(added in M5B)*.

**Renamed / represented differently vs §3 (not a redesign — same intent, milestone's naming):**
- Analytics facts consolidated to `fact_orders` / `fact_products` / `fact_customers` / `fact_marketing`. `fact_products`/`fact_customers` carry the canonical product/customer identity that §3 sketched as `dim_product`/`dim_customer`. `fact_marketing` replaces `fact_marketing_spend_daily`.
- `ref.marketplace` supersedes `dim_channel`; the Meta/Google **ad platform** is now the `ad_platform` PostgreSQL enum rather than a `dim_ad_platform` table; `dim_date` is dropped in favour of native `DATE`/`TIMESTAMP` columns with indexes.
- System tables renamed: `etl_runs` (was `etl_run_log`), `api_sync_logs` (new, per-call detail), `report_history` (was `report_generation_log`); `source_sync_state` built in M5B (see the v1.3 addendum above).

**Deferred (added in later milestones, no schema redesign required):** raw meta/google ad_sets · ads · `*_insights_period`; `raw_shopify_product_variants`; `raw_shopifyql_aggregates`; analytics line-item / refund / cohort grain tables; `order_status_rules`; `cogs_reference`; `dim_date`.

**Design principles applied:** surrogate `BIGINT` identity PKs everywhere (never UUID, never an external id as PK); external platform ids stored in their own columns; raw layer immutable (INSERT/UPSERT only); **no KPI tables** (KPIs always computed); native PostgreSQL enums for `order_status` / `sync_status` / `ad_platform`; reusable `TimestampMixin` / `AuditMixin` / `SoftDeleteMixin`.

---

## 1. System Architecture

### 1.1 High-Level Flow

```
┌───────────────────────────────────────────────────────────────────────┐
│  DATA SOURCES                                                          │
│  Shopify (Admin API + ShopifyQL) · Meta Ads API · Google Ads API       │
│  Future: Amazon SP-API · Blinkit · FirstCry                            │
│  Manual: Shopflo (CSV/export) · BIK (CSV/export)                       │
└──────────────────────────────────┬──────────────────────────────────────┘
                                    │  scheduled pulls + manual uploads
                                    ▼
┌───────────────────────────────────────────────────────────────────────┐
│  INGESTION LAYER                                                        │
│  One connector per source, common interface (fetch → normalize →       │
│  upsert). Incremental sync via watermarks. Every run logged.           │
└──────────────────────────────────┬──────────────────────────────────────┘
                                    ▼
┌───────────────────────────────────────────────────────────────────────┐
│  POSTGRESQL — RAW LAYER  (schema: raw)                                 │
│  raw_shopify_*, raw_meta_*, raw_google_*, raw_manual_*                 │
│  Near-1:1 with source API payloads. Append-only, source ID is unique.  │
└──────────────────────────────────┬──────────────────────────────────────┘
                                    │  transformation jobs
                                    │  (cleaning, status classification,
                                    │   currency/unit normalization,
                                    │   cross-platform ID mapping)
                                    ▼
┌───────────────────────────────────────────────────────────────────────┐
│  POSTGRESQL — REFERENCE + ANALYTICS LAYER (schema: ref / analytics)    │
│  dim_date, dim_product, dim_customer, dim_channel, dim_campaign …       │
│  fact_orders, fact_order_line_items, fact_refunds,                     │
│  fact_marketing_spend_daily, fact_customer_cohort                      │
└──────────────────────────────────┬──────────────────────────────────────┘
                                    ▼
┌───────────────────────────────────────────────────────────────────────┐
│  BUSINESS LOGIC LAYER  (single source of truth for every formula)      │
│  revenue · orders · aov · roas · customers · marketing · products      │
│  · cleaning · cohorts                                                  │
└───────────────┬───────────────────────────────────┬─────────────────────┘
                 ▼                                   ▼
┌─────────────────────────────┐         ┌─────────────────────────────────┐
│  API LAYER                    │         │  WEEKLY REPORT GENERATOR          │
│  REST endpoints, thin —        │         │  Scheduled job, calls the SAME    │
│  delegates all math to the    │         │  business-logic modules directly  │
│  business logic layer          │         │  (in-process, not over HTTP) →    │
└───────────────┬─────────────────┘         │  Jinja2 template → static HTML    │
                 ▼                           └─────────────────────────────────┘
┌─────────────────────────────┐
│  REACT DASHBOARD               │
│  CEO · Marketing · Finance ·   │
│  Products · Operations ·       │
│  Customer Analytics            │
└─────────────────────────────┘
```

### 1.2 Why this shape

- **Raw → Analytics separation** means a bug in a KPI formula is fixed by re-running a transformation job against untouched raw data, never by re-pulling from Shopify/Meta.
- **Business logic sits below both the API and the report generator**, not inside either. The API is a thin HTTP wrapper; the report generator is a thin templating wrapper. Neither is allowed to contain a formula.
- **The dashboard never talks to source platforms directly.** All Shopify/Meta/Google credentials live only in the ingestion layer.

### 1.3 Execution model

This is a **modular monolith**, not microservices — one backend codebase with clearly separated internal modules (ingestion / business logic / API / reports), one Postgres database, one frontend app. At Dabble's scale (single company, handful of ad accounts, one Shopify store today) microservices would add operational overhead with no benefit. Split into services later only if a specific module (e.g. ingestion) needs independent scaling or deploy cadence.

---

## 2. Folder Structure

```
hbf-dashboards/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI app entrypoint
│   │   ├── core/
│   │   │   ├── config.py               # env/config loading
│   │   │   ├── logging.py
│   │   │   └── scheduler.py            # cron/job registration (ingestion + weekly report)
│   │   ├── ingestion/
│   │   │   ├── base.py                 # shared connector interface (fetch/normalize/upsert)
│   │   │   ├── shopify/
│   │   │   │   ├── orders.py
│   │   │   │   ├── products.py
│   │   │   │   ├── customers.py
│   │   │   │   ├── refunds.py
│   │   │   │   └── inventory.py
│   │   │   ├── meta/
│   │   │   │   ├── campaigns.py
│   │   │   │   └── insights.py
│   │   │   ├── google_ads/
│   │   │   │   ├── campaigns.py
│   │   │   │   └── insights.py
│   │   │   └── manual/
│   │   │       ├── shopflo.py          # CSV/export loader
│   │   │       └── bik.py              # CSV/export loader
│   │   ├── db/
│   │   │   ├── models/
│   │   │   │   ├── raw/                # one file per raw table
│   │   │   │   ├── reference/          # dim_* models
│   │   │   │   └── analytics/          # fact_* models
│   │   │   ├── migrations/             # Alembic
│   │   │   └── session.py
│   │   ├── transform/                  # raw → analytics jobs
│   │   │   ├── clean_orders.py         # cancelled/refunded/fraud/voided logic
│   │   │   ├── build_facts.py
│   │   │   └── campaign_mapping.py     # unify meta/google campaign IDs → dim_campaign
│   │   ├── business_logic/             # SINGLE SOURCE OF TRUTH for all KPIs
│   │   │   ├── revenue.py
│   │   │   ├── orders.py
│   │   │   ├── aov.py
│   │   │   ├── roas.py                 # incl. blended ROAS
│   │   │   ├── customers.py            # repeat rate, LTV, cohorts
│   │   │   ├── marketing.py            # CTR/CPC/CPM/CAC per platform
│   │   │   ├── products.py
│   │   │   └── cleaning.py             # shared order-status rules
│   │   ├── api/
│   │   │   ├── dashboard.py
│   │   │   ├── orders.py
│   │   │   ├── products.py
│   │   │   ├── marketing.py
│   │   │   ├── finance.py
│   │   │   ├── cohorts.py
│   │   │   ├── customers.py
│   │   │   └── reports.py
│   │   ├── reports/
│   │   │   ├── templates/              # Jinja2 HTML templates (mirrors dashboard layout)
│   │   │   ├── generator.py            # calls business_logic directly, renders HTML
│   │   │   └── distribute.py           # email/Slack delivery (future)
│   │   ├── schemas/                    # Pydantic request/response models
│   │   └── snapshots/                  # append-only point-in-time captures (inventory / campaign / daily-revenue)
│   ├── tests/
│   │   ├── ingestion/
│   │   ├── business_logic/             # highest-value tests — pin every formula
│   │   └── api/
│   └── pyproject.toml
├── frontend/
│   └── (Next.js/React app — CEO, Marketing, Finance, Products, Operations,
│        Customer Analytics pages; consumes backend API only)
├── infra/
│   ├── docker-compose.yml              # postgres + backend + frontend, local dev
│   └── .env.example
├── docs/
│   ├── ARCHITECTURE.md                 # this document
│   └── kpi_definitions.md              # formula glossary, filled in during implementation
└── README.md
```

**Why this shape:** every top-level folder under `app/` corresponds to one row in the architecture diagram (§1.1). An engineer can locate any piece of logic by asking "which stage of the pipeline is this?" No `utils/` or `helpers/` catch-all — those are where business logic quietly leaks into the wrong layer.

---

## 3. PostgreSQL Design

Three schemas, matching the three boxes in §1.1:

- **`raw`** — near-verbatim source data, one table set per source.
- **`ref`** — reference/dimension tables, shared across all facts.
- **`analytics`** — cleaned, derived, aggregated fact tables. This is what the business logic layer and API read from. Dashboard/report queries should never touch `raw` directly.

Plus a small **`system`** schema for ingestion bookkeeping.

### 3.1 `raw` schema

| Table | Purpose | Primary Key | Notes |
|---|---|---|---|
| `raw_shopify_orders` | One row per Shopify order, full payload fields (financial_status, fulfillment_status, cancel_reason, tags, totals, currency) | `shopify_order_id` | Upserted on every sync; `updated_at` from Shopify drives incremental pulls |
| `raw_shopify_line_items` | One row per line item per order | `shopify_line_item_id` | FK → `raw_shopify_orders.shopify_order_id`; FK → `raw_shopify_products.shopify_product_id` |
| `raw_shopify_refunds` | One row per refund event | `shopify_refund_id` | FK → `raw_shopify_orders.shopify_order_id`; includes refunded line items + amount |
| `raw_shopify_transactions` | Payment/gateway transactions (sale, refund, void, auth) | `shopify_transaction_id` | FK → `raw_shopify_orders.shopify_order_id`; used to reconcile financial_status |
| `raw_shopify_customers` | Customer records | `shopify_customer_id` | Includes accepts_marketing, orders_count, total_spent (platform-reported, not trusted — recomputed in analytics) |
| `raw_shopify_products` | Product catalog | `shopify_product_id` | — |
| `raw_shopify_product_variants` | Variant-level (SKU, price, cost if available) | `shopify_variant_id` | FK → `raw_shopify_products.shopify_product_id` |
| `raw_shopify_inventory_levels` | Inventory snapshots per location per variant | `(shopify_inventory_item_id, location_id, snapshot_date)` | Snapshot table, not a stream |
| `raw_shopifyql_aggregates` | Pre-aggregated ShopifyQL pulls (sessions, conversion rate — metrics not available at order-grain) | `(metric_name, dimension, date)` | Used for traffic/conversion-rate KPIs Shopify Admin API doesn't expose |
| `raw_meta_campaigns` | Campaign metadata (name, objective, status) | `meta_campaign_id` | — |
| `raw_meta_adsets` | Ad set metadata | `meta_adset_id` | FK → `raw_meta_campaigns.meta_campaign_id` |
| `raw_meta_ads` | Ad-level metadata | `meta_ad_id` | FK → `raw_meta_adsets.meta_adset_id` |
| `raw_meta_insights_daily` | Daily performance, `time_increment=1` grain — spend, impressions, clicks, actions[] | `(meta_campaign_id, date)` | Drives trend charts only |
| `raw_meta_insights_period` | Same metrics pulled with **no** time_increment for an exact period total | `(meta_campaign_id, period_start, period_end)` | Drives KPI totals — see §9.2 (period vs. daily drift) |
| `raw_google_campaigns` | Campaign metadata | `google_campaign_id` | — |
| `raw_google_ad_groups` | Ad group metadata | `google_ad_group_id` | FK → `raw_google_campaigns.google_campaign_id` |
| `raw_google_ads` | Ad-level metadata | `google_ad_id` | FK → `raw_google_ad_groups.google_ad_group_id` |
| `raw_google_insights_daily` | Daily spend/clicks/impressions/conversions | `(google_campaign_id, date)` | Drives trend charts |
| `raw_google_insights_period` | Period-total pull, same rationale as Meta | `(google_campaign_id, period_start, period_end)` | Drives KPI totals |
| `raw_manual_shopflo` | Raw uploaded Shopflo export rows | `(upload_batch_id, row_number)` | Checkout/COD/RTO data — schema TBD once export format reviewed |
| `raw_manual_bik` | Raw uploaded BIK export rows | `(upload_batch_id, row_number)` | WhatsApp/marketing engagement data |

### 3.2 `ref` schema (reference / dimension tables)

| Table | Purpose | Primary Key | Relationships |
|---|---|---|---|
| `dim_date` | Standard calendar dimension (date, week, month, quarter, fiscal period, is_weekend) | `date` | Referenced by every fact table for consistent period roll-ups |
| `dim_channel` | Sales channel (Shopify D2C today; Amazon/Blinkit/FirstCry when onboarded) | `channel_id` | Referenced by `fact_orders` |
| `dim_ad_platform` | Meta, Google, (future TikTok etc.) | `platform_id` | Referenced by `dim_campaign`, `fact_marketing_spend_daily` |
| `dim_campaign` | Unified campaign dimension — one row per platform campaign, mapped to a canonical `campaign_key` for cross-platform comparison/naming | `campaign_key` | FK → `dim_ad_platform`; links out to `raw_meta_campaigns`/`raw_google_campaigns` via natural keys |
| `dim_product` | Canonical product, deduplicated across future marketplaces via SKU | `product_key` | Links to `raw_shopify_products` today; extensible to Amazon ASIN etc. |
| `dim_customer` | Canonical customer, deduped identity (email/phone hash) | `customer_key` | Links to `raw_shopify_customers`; single identity even if guest-checkout creates multiple Shopify customer records |
| `order_status_rules` | Reference mapping of Shopify `financial_status` / `fulfillment_status` / `cancel_reason` / tags → cleaning classification (clean / cancelled / refunded / fraud / voided) | `rule_id` | Read by the `cleaning` business-logic module; editable without a code change |
| `marketplace_mapping` | Maps one internal product to its per-marketplace product identifiers (Shopify / Amazon / Blinkit / FirstCry) — the join that lets one canonical product be tracked across channels | `mapping_id` | FK → `dim_product` (`product_key`), FK → `dim_channel` (`channel_id`); one row per (product, channel, external product id) |
| `campaign_mapping` | Maps many platform campaigns to one internal **business campaign**, so cross-platform spend/performance can be grouped by how the business actually thinks about a campaign | `mapping_id` | FK → `dim_campaign` (`campaign_key`) → internal `business_campaign_key`; distinct from `dim_campaign`, which is one row per *platform* campaign |
| `cogs_reference` | Product cost-of-goods, for future margin/finance KPIs | `(product_key, effective_date)` | FK → `dim_product` — **future**, not required for v1 |

### 3.3 `analytics` schema (fact tables)

| Table | Purpose | Grain | Primary Key | Relationships |
|---|---|---|---|---|
| `fact_orders` | One row per cleaned order: gross revenue, cleaned/net revenue, discounts, taxes, shipping, status flags (`is_cancelled`, `is_refunded`, `is_fraud`, `is_voided`, `is_clean`), new-vs-returning flag | one row per order | `order_key` | FK → `dim_customer`, `dim_channel`, `dim_date` (order_date) |
| `fact_order_line_items` | One row per line item, with allocated discount/tax | one row per line item | `line_item_key` | FK → `fact_orders.order_key`, `dim_product` |
| `fact_refunds` | One row per refund, linked back to originating order | one row per refund event | `refund_key` | FK → `fact_orders.order_key` |
| `fact_marketing_spend_daily` | Unified daily spend/clicks/impressions/platform-reported-conversions, one row per campaign per day per platform | campaign × day | `(campaign_key, date)` | FK → `dim_campaign`, `dim_date` |
| `fact_marketing_spend_period` | Same shape but for arbitrary reporting periods, sourced from `*_insights_period` to avoid daily-sum drift | campaign × period | `(campaign_key, period_start, period_end)` | FK → `dim_campaign` |
| `fact_customer_cohort` | Cohort grain: customers grouped by first-order month, tracked revenue/orders in each subsequent period | cohort_month × period_offset | `(cohort_month, period_offset)` | Derived from `fact_orders` |
| `fact_product_performance_daily` | Per-product daily units sold, revenue, refund rate | product × day | `(product_key, date)` | FK → `dim_product`, `dim_date` |

### 3.4 `system` schema

| Table | Purpose | Primary Key |
|---|---|---|
| `source_sync_state` | Per-source watermark (last successful cursor/timestamp) for incremental ingestion | `source_name` |
| `etl_run_log` | Every ingestion/transform run: start/end time, rows processed, success/failure, error message | `run_id` |
| `report_generation_log` | Every weekly report run: period covered, generated_at, output path, status | `report_id` |

### 3.5 Notes on relationships

- Every fact table carries a `dim_date` foreign key on its primary date field, enabling consistent week/month/quarter roll-ups everywhere without repeating date-bucketing logic per query.
- `dim_campaign` is the join point that makes **blended** marketing metrics possible — Meta and Google campaigns are heterogeneous by nature, so this table is deliberately thin (platform, canonical name, campaign_key) rather than trying to force a shared attribute schema.
- `fact_orders.is_clean` is a derived boolean (`NOT (is_cancelled OR is_fraud OR is_voided)`), with `net_revenue` further subtracting refunded amounts even on otherwise-clean orders. This is the single field every KPI module reads for "clean revenue" — see §9.1.

---

## 4. Data Source Breakdown

### 4.1 Shopify (primary — revenue source of truth)

| Entity | What it contains | Ingestion method |
|---|---|---|
| Orders | Order header: totals, currency, financial/fulfillment status, cancel reason, tags, customer link | Admin API (order-level detail, needed for cleaning logic) |
| Line Items | Product/variant/quantity/price per order | Admin API |
| Refunds | Refund amount, refunded line items, reason | Admin API |
| Transactions | Gateway-level sale/refund/void/auth events | Admin API — used to cross-check financial_status |
| Customers | Identity, marketing consent, platform-reported order history | Admin API |
| Products & Variants | Catalog, SKU, price | Admin API |
| Inventory | Stock levels per location | Admin API |
| Aggregated traffic/conversion metrics | Sessions, conversion rate, sales by traffic source — not available at order grain | ShopifyQL |

**Why both Admin API and ShopifyQL:** order-level detail (needed for the cleaning rules and line-item product analysis) only comes from the Admin API. Session/traffic/conversion-rate metrics are Shopify-computed aggregates not reconstructable from order data, so ShopifyQL fills that specific gap. This is an explicit two-source pull for one platform, not redundancy.

### 4.2 Meta Ads

| Entity | What it contains |
|---|---|
| Campaigns | Name, objective, status |
| Ad Sets | Targeting-level grouping |
| Ads | Creative-level grouping |
| Daily Insights | Spend, impressions, clicks, reach, and the `actions[]` array (landing page views, add-to-cart, checkout-initiated, platform-reported purchases/purchase value) at `time_increment=1` |
| Period Insights | Same metrics with no time_increment, for exact period totals |

Platform-reported purchase/revenue values **are captured** (for CAC/CPA diagnostics and Shopify-vs-platform discrepancy monitoring) but are explicitly never written into a revenue KPI — see Business Principles.

### 4.3 Google Ads

| Entity | What it contains |
|---|---|
| Campaigns | Name, channel type, status |
| Ad Groups | Grouping under campaign |
| Ads | Creative-level grouping |
| Daily Insights | Spend, impressions, clicks, platform-reported conversions/conversion value |
| Period Insights | Exact period totals, same rationale as Meta |

### 4.4 Future Sources

| Source | What it will add | Design impact today |
|---|---|---|
| Amazon SP-API | Orders, listings, inventory, advertising spend | `dim_channel` and `fact_orders.channel_id` already exist to accommodate a second revenue-bearing channel without a schema redesign — see §9.4 |
| Blinkit | Quick-commerce orders/inventory | Same channel extension point |
| FirstCry | Marketplace orders | Same channel extension point |

### 4.5 Manual Sources

| Source | What it contains | Ingestion method |
|---|---|---|
| Shopflo | Checkout funnel / COD / RTO data | Manual CSV export upload → `raw_manual_shopflo`, parsed by a dedicated loader once the export schema is confirmed |
| BIK | WhatsApp/conversational marketing engagement | Manual CSV export upload → `raw_manual_bik` |

Manual sources get their own uploader endpoint/UI (admin-only) rather than a scheduled connector. Schema for these two raw tables is intentionally left loose (`raw_manual_*` as near-passthrough) until real export samples are reviewed — do not guess their structure in advance.

---

## 5. Business Logic Layer

One module per KPI domain, living in `backend/app/business_logic/`. Every module takes cleaned `analytics` data in and returns numbers; none of them touch the API or template layer, and none of them re-query raw tables.

| Module | Responsibility |
|---|---|
| `cleaning` | Owns the cancelled/refunded/fraud/voided classification (reads `order_status_rules`), produces `is_clean` / `net_revenue` per order. Every other module depends on this one's output — never reimplements it. |
| `revenue` | Gross revenue, net/clean revenue, revenue by channel/period, WoW/MoM deltas |
| `orders` | Order counts (gross, clean), cancellation rate, refund rate |
| `aov` | Average order value (clean revenue / clean orders), by period/channel |
| `roas` | Per-platform ROAS (Meta, Google) and **Blended ROAS** = clean Shopify revenue ÷ (Meta spend + Google spend), by period |
| `marketing` | CTR, CPC, CPM, cost-per-purchase (platform-reported), spend distribution by campaign/platform, funnel (impressions → clicks → LPV → ATC → checkout → purchase) |
| `customers` | New vs. returning classification, repeat purchase rate, customer LTV, cohort retention |
| `products` | Best/worst sellers, sell-through, revenue/units by product, refund rate by product |
| `finance` *(future)* | Gross margin using `cogs_reference` — not required for v1, table already reserved |

**Rule enforced across all modules:** additive metrics (revenue, spend, orders, clicks) are always summed from the finest grain available; ratio metrics (ROAS, AOV, CTR, CPM) are always derived from summed totals, never averaged across sub-periods. This mirrors a hard-won lesson from the existing Meta dashboard build — averaging ratios silently produces wrong numbers at any aggregation boundary.

---

## 6. API Layer

REST, versioned under `/api/v1`. Every endpoint accepts a `since`/`until` (or `preset`) date range and an optional `channel`/`platform` filter where relevant. All endpoints are thin — they call one or more business-logic modules and serialize the result; no formula lives in a route handler.

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/dashboard/summary` | Executive KPI snapshot — revenue, orders, AOV, blended ROAS, spend, repeat rate, WoW/MoM deltas |
| `GET /api/v1/orders` | Order-level list/detail with cleaning status, filterable |
| `GET /api/v1/products` | Product performance list |
| `GET /api/v1/products/{product_key}` | Single product detail/trend |
| `GET /api/v1/marketing/meta` | Meta campaign performance |
| `GET /api/v1/marketing/google` | Google campaign performance |
| `GET /api/v1/marketing/blended` | Cross-platform spend + blended ROAS |
| `GET /api/v1/finance` | Margin/profitability *(future — stubbed until `cogs_reference` populated)* |
| `GET /api/v1/customers` | Customer list, new vs. returning, LTV |
| `GET /api/v1/cohorts` | Cohort retention matrix |
| `GET /api/v1/reports/weekly` | List generated weekly reports (history, links) |
| `POST /api/v1/reports/weekly/generate` | Trigger an on-demand report generation run (admin) |
| `GET /api/v1/sync/status` | Ingestion health — last successful sync per source, from `source_sync_state`/`etl_run_log` (admin) |
| `POST /api/v1/manual-upload/{source}` | Upload a Shopflo/BIK export (admin) |
| `GET /api/v1/health` | Liveness/readiness probe |

---

## 7. Dashboard Modules

React app, one route/page per module, all reading exclusively from the API layer (§6).

| Page | Contents |
|---|---|
| **Executive Summary (CEO)** | Top-line KPIs (net revenue, orders, AOV, blended ROAS, total spend), WoW/MoM trend, channel mix, alerts (e.g. ROAS below threshold) |
| **Marketing** | Meta + Google spend/performance, blended ROAS trend, funnel, campaign-level table, focus-area callouts (scale up / reallocate) |
| **Finance** | Revenue breakdown, refund/cancellation impact, margin *(future)* |
| **Products** | Best/worst sellers, revenue by product, inventory status, refund rate by product |
| **Operations** | Fulfillment status breakdown, cancellation/RTO trends (Shopflo once integrated) |
| **Customer Analytics** | New vs. returning split, repeat purchase rate, cohort retention grid, LTV distribution |
| **Admin / Settings** | Source sync status, manual upload UI, report generation history |

Each page maps 1:1 to an API domain in §6 and a business-logic module in §5 — no page invents a metric that doesn't already exist in the business logic layer.

---

## 8. Weekly Report Generator

**Principle:** the report is not a second calculation path — it is a scheduled rendering of the same business-logic outputs the dashboard displays.

**Flow:**
1. A scheduled job (weekly, e.g. Monday 06:00) runs inside the same backend process that serves the API.
2. It calls the `business_logic` modules **directly** (in-process function calls, not HTTP requests to its own API) with the prior week's date range.
3. Results are passed into Jinja2 HTML templates under `reports/templates/`, styled to match the HBF-style report layout (section per dashboard module: summary, marketing, products, customers).
4. Rendered HTML is written to storage and logged in `report_generation_log` (period covered, path, timestamp, status).
5. `GET /api/v1/reports/weekly` exposes report history to the dashboard's Admin page; `POST /api/v1/reports/weekly/generate` allows an on-demand re-run for a custom period.
6. Distribution (email/Slack) is a thin, separate step (`reports/distribute.py`) — not required for v1, deliberately decoupled from generation so it can be added without touching calculation code.

**Why in-process rather than the generator calling its own API over HTTP:** avoids a self-referential network hop, avoids needing report-generation auth against its own API, and guarantees byte-identical numbers to what the dashboard shows at the same moment (no serialization/rounding divergence between two code paths).

---

## 9. Design Decisions & Trade-offs

**9.1 — Cleaning logic lives in a reference table (`order_status_rules`), not hardcoded.**
Shopify's cancel reasons, tags, and fraud signals evolve, and the business will want to tune what counts as "fraud" without a deploy. Trade-off: an extra join on every order read, and the rules table itself needs an audit trail if wrong values ever slip through — acceptable given order volume is not large enough for this join to matter performance-wise.

**9.2 — Both daily and period-level pulls for Meta/Google.**
Directly reused from a proven lesson on the existing Meta Ads dashboard: summing daily-attribution rows drifts from the platform's own period totals at 7-day-attribution-window boundaries. Storing both `*_insights_daily` (trend charts) and `*_insights_period` (KPI totals) costs roughly double the ad-platform API calls but eliminates a whole class of "why don't these numbers match Ads Manager" bugs. Non-negotiable given this was already independently discovered and validated.

**9.3 — Python backend, Next.js/React frontend.**
Ingestion and business logic are data-engineering-heavy (pandas-style aggregation, multiple SDKs, scheduled jobs) — Python's ecosystem (FastAPI, SQLAlchemy, APScheduler/Celery) fits better than Node here. The frontend stays React/Next.js, consistent with the existing Meta Ads dashboard build, so dashboard components/patterns can eventually be shared or migrated. **This is a recommendation, not a lock-in** — flagging it explicitly since it's a genuine fork in the road; confirm before implementation starts if a single-language (all-TypeScript) stack is preferred instead.

**9.4 — `dim_channel` exists now even though only Shopify is live.**
Costs one extra FK on `fact_orders` today. Avoids a schema migration and a backfill when Amazon/Blinkit/FirstCry are onboarded as revenue-bearing channels later. When that happens, the "Revenue Source of Truth" business principle itself will need a documented update (revenue becomes "Shopify + onboarded marketplaces' own order data," still never ad-platform-reported) — flagged here so it isn't forgotten.

**9.5 — KPIs are never stored; they are always computed.**
An earlier draft proposed a precomputed `fact_kpi_daily` rollup for speed. That is removed (Milestone-2 refinement): storing KPIs creates a second place a number can live, and therefore a way for the dashboard and the report to disagree — and it must be re-synced on every raw reprocess. Instead every KPI is computed on demand from the fact tables by the business-logic layer. Trade-off: heavier read-time queries — mitigated by indexing, and if a genuine hot path emerges, a *derived* materialized view (still generated from facts, never hand-written), not a stored-KPI table. Point-in-time state that is genuinely unrecoverable (inventory levels, campaign state, a frozen daily-revenue figure) is captured append-only under `snapshots/` — that is raw state, not a KPI.

**9.6 — Modular monolith, not microservices.**
See §1.3. Revisit only if a specific module needs independent scaling/deploy — not a default assumption for a single-company internal tool.

---

## 10. Assumptions

- Single Shopify store, single currency, for v1 (multi-currency/multi-store is a future extension of `dim_channel`, not addressed here).
- Shopify Admin API access and Meta/Google Ads API access (with appropriate scopes) will be available via API tokens, similar to the existing Meta Ads dashboard's `.env.local` pattern.
- Shopflo and BIK will be integrated via manual export upload initially; a real API integration (if one exists) is a later upgrade of the ingestion layer only — the `raw_manual_*` → `analytics` path doesn't change.
- "Fraud" order classification is Shopify-flag-driven (Shopify's own fraud analysis/tags) for v1 — no separate fraud-detection model.
- Report distribution (email/Slack) and authentication/access-control for the dashboard are out of scope for this document and will be designed separately.
- COGS/margin data is not currently available in any source system — the `finance` module and `cogs_reference` table are reserved but not part of the v1 build.

---

## 11. Future Expansion Notes

- **New marketplace onboarding** (Amazon, Blinkit, FirstCry): add a `raw_<source>_orders` set, a transform job that maps it into `fact_orders` with the correct `channel_id`, and extend the Blended ROAS / revenue modules to include the new channel's clean revenue. No change to `dim_*` structure required.
- **New ad platform** (e.g. TikTok Ads): add a row to `dim_ad_platform`, a `raw_<platform>_*` set mirroring the Meta/Google shape (campaigns/adsets/ads/insights_daily/insights_period), and the platform's spend flows into `fact_marketing_spend_daily`/`_period` automatically since Blended ROAS sums across all platforms in that table.
- **Finance/margin module**: activate once COGS data is available — populate `cogs_reference`, implement `business_logic/finance.py`, add `/api/v1/finance` real logic, add the Finance dashboard page's real content.
- **Report distribution**: email/Slack delivery of the weekly HTML report, built on top of `reports/distribute.py` without touching the generator.
- **Alerting**: threshold-based alerts (e.g. blended ROAS drop, spend spike) could be layered on top of the computed KPIs / analytics fact tables as a new small module — deliberately not designed here since it wasn't requested.

---

## 12. Summary

Data flows one direction: **source → raw → cleaned/analytics → business logic → (API + report generator) → (dashboard + HTML report)**. Revenue only ever originates from Shopify. Every ratio metric is derived from summed totals, never averaged. The dashboard and the weekly report are two renderings of one calculation layer, never two calculations. This is the contract the rest of the build must not break.
