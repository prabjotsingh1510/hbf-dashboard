"""Shared primitives every calculator builds on.

Pure functions over ``Decimal`` and ``date`` — no I/O, no state, no knowledge of the engine. They
exist so the rules that are easy to get wrong are only implemented once:

* :mod:`money` — Decimal everywhere, round once at the edge, refuse mixed currencies.
* :mod:`percentages` — ratios from totals; there is deliberately no "average a ratio" helper.
* :mod:`growth` — undefined baselines return ``None`` rather than a fabricated number.
* :mod:`dates` — inclusive periods, equal-length comparison windows.
* :mod:`formatting` — one renderer, so the dashboard and the report cannot disagree.
"""

from app.business_logic.shared.dates import DateRange, last_n_days
from app.business_logic.shared.formatting import (
    UNDEFINED,
    format_count,
    format_delta,
    format_money,
    format_percentage,
    format_ratio,
)
from app.business_logic.shared.growth import absolute_change, growth_rate, is_improvement
from app.business_logic.shared.money import (
    MONEY_SCALE,
    ZERO,
    quantize_money,
    require_single_currency,
    sum_money,
)
from app.business_logic.shared.percentages import ONE_HUNDRED, basis_points, percentage, safe_ratio

__all__ = [
    "MONEY_SCALE",
    "ONE_HUNDRED",
    "UNDEFINED",
    "ZERO",
    "DateRange",
    "absolute_change",
    "basis_points",
    "format_count",
    "format_delta",
    "format_money",
    "format_percentage",
    "format_ratio",
    "growth_rate",
    "is_improvement",
    "last_n_days",
    "percentage",
    "quantize_money",
    "require_single_currency",
    "safe_ratio",
    "sum_money",
]
