"""Ratio and percentage primitives.

These exist to make ``ARCHITECTURE.md §5``'s hard rule easy to obey:

    Additive metrics are summed from the finest grain available; ratio metrics are **derived from
    summed totals, never averaged across sub-periods.**

Averaging ratios is the failure this codebase already paid for once on the Meta dashboard: the mean
of daily ROAS is not the period ROAS, and it is wrong in a way that still looks like a number. So
there is deliberately **no** ``average_ratio`` helper here — a ratio is built from two totals, and
:func:`safe_ratio` is the only sanctioned way to divide them.
"""

from __future__ import annotations

from decimal import Decimal

from app.business_logic.shared.money import ZERO

ONE_HUNDRED = Decimal("100")


def safe_ratio(numerator: Decimal, denominator: Decimal) -> Decimal | None:
    """``numerator / denominator``, or ``None`` when the denominator is zero.

    ``None`` rather than 0: "no orders, so AOV is undefined" and "AOV is ₹0" are different facts, and
    collapsing them makes an empty period look like a catastrophic one. Callers decide how to present
    an undefined ratio; the KPI layer refuses to invent a value.
    """
    if denominator == ZERO:
        return None
    return numerator / denominator


def percentage(part: Decimal, whole: Decimal) -> Decimal | None:
    """``part`` as a percentage of ``whole`` (0-100 scale), or ``None`` if ``whole`` is zero."""
    ratio = safe_ratio(part, whole)
    return None if ratio is None else ratio * ONE_HUNDRED


def basis_points(part: Decimal, whole: Decimal) -> Decimal | None:
    """``part`` of ``whole`` in basis points, or ``None`` if ``whole`` is zero."""
    ratio = safe_ratio(part, whole)
    return None if ratio is None else ratio * Decimal("10000")
