"""Business-logic layer — the single source of truth for every KPI.

KPIs are always COMPUTED from analytics fact tables and never stored. The API and the weekly
report generator both call these modules so the numbers can never diverge. Not implemented in the
backend-foundation milestone.
"""
