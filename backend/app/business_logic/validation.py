"""Reusable checks calculators run before they compute.

The rule behind all of them: **refuse rather than guess**. A KPI built on data it cannot trust is
worse than a missing KPI, because a missing one is obvious and a wrong one gets acted on.

Two shapes, matching :meth:`BaseCalculator.validate`'s contract:

* ``require_*`` — raise :class:`~app.business_logic.exceptions.ValidationError`. The number cannot be
  produced honestly, so it isn't.
* ``warn_*`` — return a message. The number is usable but deserves a footnote.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

from app.business_logic.context import BusinessContext
from app.business_logic.exceptions import (
    CurrencyMismatchError,
    MissingDataError,
    ValidationError,
)
from app.business_logic.shared.money import ZERO


def require_fields(row: Any, fields: Sequence[str], *, context: str) -> None:
    """Every field must be present and non-``None`` on ``row``."""
    missing = [f for f in fields if getattr(row, f, None) is None]
    if missing:
        raise MissingDataError(
            f"{context}: missing required field(s) {', '.join(missing)}.",
            detail={"missing": missing},
        )


def require_currency(context_: BusinessContext, currencies: Iterable[str], *, name: str) -> None:
    """Every amount must be in the context's currency.

    Combining currencies silently is the failure mode this prevents: the total is arithmetically
    valid and financially meaningless.
    """
    foreign = sorted({c for c in currencies if c and c != context_.currency})
    if foreign:
        raise CurrencyMismatchError(
            f"{name}: data is in {', '.join(foreign)} but the context currency is "
            f"{context_.currency}.",
            detail={"expected": context_.currency, "found": foreign},
        )


def require_within_period(context_: BusinessContext, dates: Iterable[Any], *, name: str) -> None:
    """Every row must fall inside the requested period.

    Guards the commonest silent error in reporting: rows loaded with the wrong window, producing a
    number that answers a question nobody asked.
    """
    strays = [d for d in dates if d is not None and not context_.period.contains(d)]
    if strays:
        raise ValidationError(
            f"{name}: {len(strays)} row(s) fall outside {context_.period}. "
            f"The caller loaded the wrong window.",
            detail={"period": str(context_.period), "first_strays": [str(d) for d in strays[:5]]},
        )


def require_non_negative(value: Decimal, *, name: str) -> None:
    """Refuse a negative where one is impossible (gross revenue, spend, counts)."""
    if value < ZERO:
        raise ValidationError(
            f"{name}: expected a non-negative value, got {value}.",
            detail={"value": str(value)},
        )


def require_no_duplicates(keys: Iterable[Any], *, name: str) -> None:
    """Refuse duplicate business keys.

    A duplicated order double-counts revenue. Cheap to check here; expensive to notice in a board
    report.
    """
    seen: set[Any] = set()
    duplicates: set[Any] = set()
    for key in keys:
        if key in seen:
            duplicates.add(key)
        seen.add(key)
    if duplicates:
        raise ValidationError(
            f"{name}: {len(duplicates)} duplicate key(s) would be double-counted.",
            detail={"duplicates": [str(d) for d in sorted(duplicates, key=str)[:5]]},
        )


def warn_if_empty(rows: Sequence[Any], *, name: str) -> list[str]:
    """A footnote, not a refusal — a genuinely empty period is a fact worth stating."""
    if len(rows) == 0:
        return [f"{name}: no rows in this period; the value reflects an empty period."]
    return []


def warn_if_partial_period(context_: BusinessContext, *, today: Any, name: str) -> list[str]:
    """Flag a period that has not finished yet, so a partial number is not read as a final one."""
    if context_.period.end >= today:
        return [
            f"{name}: {context_.period} includes today and is still accruing; "
            f"treat it as provisional."
        ]
    return []
