"""KPI calculators, one package per business domain.

Each domain owns its formulas and declares what it needs from the others as dependencies; nothing
here imports another calculator directly (see ``BaseCalculator``). The engine derives the execution
order from those declarations, so adding a KPI never means editing an order list.

Empty in Milestone 6A — the framework landed first, deliberately, so every calculator in 6B is born
with caching, validation, failure isolation and metrics already handled.
"""
