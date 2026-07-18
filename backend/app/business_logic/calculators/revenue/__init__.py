"""Revenue calculators.

Gross / net / clean revenue, revenue by channel and period, and its WoW/MoM deltas.

Revenue originates from Shopify order data only (ADR-001). No calculator here may derive revenue
from an ad platform's reported conversion value.

Empty by design: Milestone 6A built the KPI framework; the calculators land in 6B. Add one by
subclassing ``BaseCalculator`` and registering it — see ``docs/BUSINESS_LOGIC_ARCHITECTURE.md``.
"""
