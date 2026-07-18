"""Period-over-period growth primitives.

Growth is the second-most-misreported number after ratios, almost always because of the zero-baseline
case: "revenue went from 0 to 50,000" has no meaningful percentage, and reporting it as +100%, +∞, or
0% are all lies of different shapes. :func:`growth_rate` returns ``None`` and lets the presentation
layer say "new" — which is what a reader actually wants to know.
"""

from __future__ import annotations

from decimal import Decimal

from app.business_logic.shared.money import ZERO
from app.business_logic.shared.percentages import ONE_HUNDRED


def absolute_change(current: Decimal, previous: Decimal) -> Decimal:
    """``current - previous``. Always defined, including from a zero baseline."""
    return current - previous


def growth_rate(current: Decimal, previous: Decimal) -> Decimal | None:
    """Percentage change from ``previous`` to ``current``, or ``None`` from a zero baseline.

    ``None`` means "undefined", not "flat" — see the module docstring. A negative baseline (possible
    for net revenue in a period dominated by refunds) is also undefined: the sign of the denominator
    would invert the meaning of the result.
    """
    if previous <= ZERO:
        return None
    return ((current - previous) / previous) * ONE_HUNDRED


def is_improvement(current: Decimal, previous: Decimal, *, higher_is_better: bool = True) -> bool:
    """Whether the movement is good for the business.

    Direction is explicit because it is not inferable from the number: revenue rising is good, refund
    rate rising is not, and only the calculator knows which it owns.
    """
    return current > previous if higher_is_better else current < previous
