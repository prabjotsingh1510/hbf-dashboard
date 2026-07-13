# Business Logic Layer

The **single source of truth for every KPI**. The API and the weekly report generator both call
these modules, so a number can never diverge between the dashboard and a report.

## Rules

- **KPIs are computed, never stored.** There is no KPI table in the database. Every KPI is derived
  on demand from the `analytics` fact tables (`fact_orders`, `fact_products`, `fact_customers`,
  `fact_marketing`).
- **No business logic in models.** Database models (`app/db/models/**`) represent data only. All
  calculation, cleaning classification, and derivation lives here.
- **Additive vs. ratio.** Additive metrics (revenue, spend, orders, clicks) are summed from the
  finest grain; ratio metrics (ROAS, AOV, CTR, CPM) are derived from summed totals — never averaged
  across sub-periods.
- **Revenue truth is Shopify only.** No KPI derives revenue from an ad platform.

## Status

Not implemented in the database-layer milestone. This README reserves the contract that the KPI
engine milestone will fulfil. See `docs/kpi_definitions.md` for the KPI catalogue and
`docs/ARCHITECTURE.md §5` for module responsibilities.
