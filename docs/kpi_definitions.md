# KPI Definitions

**Status:** Placeholders only — formulas are intentionally undefined at this stage.

This is the canonical glossary for every KPI in the Dabble Analytics system. It is created during
the **Backend Foundation** milestone as a stub: each KPI has a reserved entry, but **no formulas
are defined yet**. Formulas, exact inputs, and edge-case rules are filled in when the business-logic
layer is implemented (a later milestone).

## Ground rules (already fixed by the architecture)

- **KPIs are never stored.** They are always computed on demand from the `analytics` fact tables.
  There is no precomputed KPI table. (See `docs/ARCHITECTURE.md §3.3` and refinement notes.)
- **Revenue truth is Shopify only.** No KPI derives revenue from an ad platform. Meta/Google supply
  spend and performance, never revenue.
- **Additive vs. ratio.** Additive metrics (revenue, spend, orders, clicks) are summed from the
  finest grain; ratio metrics (ROAS, AOV, CTR, CPM) are derived from summed totals — never averaged
  across sub-periods.
- **Cleaned revenue.** Revenue KPIs use cleaned/net revenue (cancelled / refunded / fraud / voided
  handled by the `cleaning` module) — never raw gross.

Each KPI below is owned by a single business-logic module (`docs/ARCHITECTURE.md §5`).

---

## Legend

Each entry reserves these fields, to be completed later:

- **Definition** — plain-English meaning. _TBD_
- **Formula** — exact computation. _TBD — no formulas at this stage._
- **Source** — the fact table(s) it is computed from.
- **Grain / filters** — supported roll-ups and filters (period, channel, platform). _TBD_

---

## Revenue — module: `revenue`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| Gross revenue | _TBD_ | _TBD_ | `fact_orders` |
| Net / clean revenue | _TBD_ | _TBD_ | `fact_orders`, `fact_refunds` |
| Revenue by channel | _TBD_ | _TBD_ | `fact_orders`, `dim_channel` |
| Revenue by period | _TBD_ | _TBD_ | `fact_orders`, `dim_date` |
| WoW / MoM revenue delta | _TBD_ | _TBD_ | `fact_orders`, `dim_date` |

## Orders — module: `orders`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| Gross order count | _TBD_ | _TBD_ | `fact_orders` |
| Clean order count | _TBD_ | _TBD_ | `fact_orders` |
| Cancellation rate | _TBD_ | _TBD_ | `fact_orders` |
| Refund rate | _TBD_ | _TBD_ | `fact_orders`, `fact_refunds` |

## Average Order Value — module: `aov`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| AOV | _TBD_ | _TBD_ | `fact_orders` |
| AOV by period / channel | _TBD_ | _TBD_ | `fact_orders`, `dim_date`, `dim_channel` |

## ROAS — module: `roas`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| Meta ROAS | _TBD_ | _TBD_ | `fact_orders`, `fact_marketing_spend_*` |
| Google ROAS | _TBD_ | _TBD_ | `fact_orders`, `fact_marketing_spend_*` |
| **Blended ROAS** | _TBD_ | _TBD (clean Shopify revenue ÷ total ad spend)_ | `fact_orders`, `fact_marketing_spend_*` |

## Marketing — module: `marketing`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| CTR | _TBD_ | _TBD_ | `fact_marketing_spend_*` |
| CPC | _TBD_ | _TBD_ | `fact_marketing_spend_*` |
| CPM | _TBD_ | _TBD_ | `fact_marketing_spend_*` |
| Cost per purchase (platform-reported) | _TBD_ | _TBD_ | `fact_marketing_spend_*` |
| Spend distribution by campaign / platform | _TBD_ | _TBD_ | `fact_marketing_spend_*`, `dim_campaign` |
| Funnel (impressions → clicks → LPV → ATC → checkout → purchase) | _TBD_ | _TBD_ | `fact_marketing_spend_*` |

## Customers — module: `customers`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| New vs. returning | _TBD_ | _TBD_ | `fact_orders`, `dim_customer` |
| Repeat purchase rate | _TBD_ | _TBD_ | `fact_orders`, `dim_customer` |
| Customer LTV | _TBD_ | _TBD_ | `fact_orders`, `dim_customer` |
| Cohort retention | _TBD_ | _TBD_ | `fact_customer_cohort` |

## Products — module: `products`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| Best / worst sellers | _TBD_ | _TBD_ | `fact_product_performance_daily` |
| Sell-through | _TBD_ | _TBD_ | `fact_product_performance_daily`, inventory snapshots |
| Revenue / units by product | _TBD_ | _TBD_ | `fact_product_performance_daily` |
| Refund rate by product | _TBD_ | _TBD_ | `fact_product_performance_daily`, `fact_refunds` |

## Finance _(future)_ — module: `finance`

| KPI | Definition | Formula | Source |
|---|---|---|---|
| Gross margin | _TBD_ | _TBD_ | `fact_orders`, `cogs_reference` |

> The `finance` module and `cogs_reference` are reserved but not part of v1 — COGS data is not yet
> available in any source system.
