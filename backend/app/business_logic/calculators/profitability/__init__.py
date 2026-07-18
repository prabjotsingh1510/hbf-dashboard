"""Profitability calculators.

Margin and contribution. Blocked on COGS, which no source system currently provides
(``ARCHITECTURE.md §10``); ``ref.cogs_reference`` is reserved for it.

Empty by design: Milestone 6A built the KPI framework; the calculators land in 6B. Add one by
subclassing ``BaseCalculator`` and registering it — see ``docs/BUSINESS_LOGIC_ARCHITECTURE.md``.
"""
