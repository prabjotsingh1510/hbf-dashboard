"""Money primitives.

Everything monetary is :class:`~decimal.Decimal`, never ``float``. The database stores
``Numeric(14, 2)`` and psycopg hands back ``Decimal``; converting to float to do arithmetic would
reintroduce binary rounding error into revenue — the one number the whole platform exists to report.

Rounding happens **once, at the edge** (:func:`quantize_money`), never between intermediate steps:
rounding each line before summing is how totals drift a rupee away from the invoice.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal

from app.business_logic.exceptions import CurrencyMismatchError

#: Money is stored as Numeric(14, 2); presentation rounds to the same scale.
MONEY_SCALE = Decimal("0.01")

ZERO = Decimal("0")


def quantize_money(value: Decimal, *, scale: Decimal = MONEY_SCALE) -> Decimal:
    """Round to the currency's scale using ROUND_HALF_UP.

    Banker's rounding (Python's default) is correct for statistics and wrong for money as the business
    reads it: 0.005 must become 0.01, not 0.00.
    """
    return value.quantize(scale, rounding=ROUND_HALF_UP)


def sum_money(values: Iterable[Decimal | None]) -> Decimal:
    """Sum amounts, treating ``None`` as absent rather than zero-with-an-opinion.

    Unrounded on purpose — see the module docstring.
    """
    total = ZERO
    for value in values:
        if value is not None:
            total += value
    return total


def require_single_currency(currencies: Iterable[str], *, context: str) -> str:
    """Return the one currency present, or refuse.

    Summing mixed currencies yields a number that looks plausible and means nothing, so this raises
    rather than warns. Multi-currency support is a future extension of the marketplace dimension
    (``ARCHITECTURE.md §10``), not something to paper over here.
    """
    distinct = {currency for currency in currencies if currency}
    if not distinct:
        raise CurrencyMismatchError(f"No currency present while computing {context}.")
    if len(distinct) > 1:
        raise CurrencyMismatchError(
            f"Refusing to combine {len(distinct)} currencies while computing {context}: "
            f"{', '.join(sorted(distinct))}.",
            detail={"currencies": sorted(distinct)},
        )
    return distinct.pop()
