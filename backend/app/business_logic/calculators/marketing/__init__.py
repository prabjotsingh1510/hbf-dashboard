"""Marketing calculators.

Spend, CTR, CPC, CPM, cost per purchase, ROAS and blended ROAS, funnel steps.

Platform-reported conversions are diagnostics only and never revenue (ADR-001). Blended ROAS is
clean Shopify revenue divided by total spend across platforms.

Empty by design: Milestone 6A built the KPI framework; the calculators land in 6B. Add one by
subclassing ``BaseCalculator`` and registering it — see ``docs/BUSINESS_LOGIC_ARCHITECTURE.md``.
"""
