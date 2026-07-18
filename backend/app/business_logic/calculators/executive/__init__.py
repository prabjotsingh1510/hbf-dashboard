"""Executive calculators.

The composite KPIs the CEO summary and the weekly report lead with.

These are mostly thin compositions — they declare the domain KPIs above as dependencies rather than
recomputing anything, so the executive view and the detail pages cannot disagree.

Empty by design: Milestone 6A built the KPI framework; the calculators land in 6B. Add one by
subclassing ``BaseCalculator`` and registering it — see ``docs/BUSINESS_LOGIC_ARCHITECTURE.md``.
"""
