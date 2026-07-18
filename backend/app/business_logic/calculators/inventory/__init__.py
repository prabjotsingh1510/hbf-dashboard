"""Inventory calculators.

Stock on hand and sell-through, from the dated inventory snapshots (ADR-022).

Inventory is a SNAPSHOT metric: a reading cannot be summed across days.

Empty by design: Milestone 6A built the KPI framework; the calculators land in 6B. Add one by
subclassing ``BaseCalculator`` and registering it — see ``docs/BUSINESS_LOGIC_ARCHITECTURE.md``.
"""
