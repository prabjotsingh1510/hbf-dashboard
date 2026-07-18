"""Presentation helpers for KPI values.

Formatting lives here rather than in the API or the report template for one reason: the dashboard and
the weekly report must render a number identically, and the only way to guarantee that is one
function. This is presentation of an already-computed value — no formatter ever changes arithmetic.
"""

from __future__ import annotations

from decimal import Decimal

from app.business_logic.shared.money import quantize_money

#: What to show where a value is genuinely undefined (see `safe_ratio` / `growth_rate`).
UNDEFINED = "—"


def format_money(value: Decimal | None, *, currency: str = "INR") -> str:
    """Format an amount with thousands separators, or the undefined marker."""
    if value is None:
        return UNDEFINED
    return f"{currency} {quantize_money(value):,}"


def format_percentage(value: Decimal | None, *, places: int = 1) -> str:
    """Format a 0-100 percentage, or the undefined marker."""
    if value is None:
        return UNDEFINED
    return f"{value:.{places}f}%"


def format_ratio(value: Decimal | None, *, places: int = 2) -> str:
    """Format a bare ratio such as ROAS (``4.20x``), or the undefined marker."""
    if value is None:
        return UNDEFINED
    return f"{value:.{places}f}x"


def format_delta(value: Decimal | None, *, places: int = 1) -> str:
    """Format a signed percentage change, keeping the ``+`` so direction survives a copy/paste."""
    if value is None:
        return UNDEFINED
    return f"{value:+.{places}f}%"


def format_count(value: int | None) -> str:
    if value is None:
        return UNDEFINED
    return f"{value:,}"
