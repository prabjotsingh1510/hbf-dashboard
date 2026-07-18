"""Tests for the validation helpers and result objects.

The rule under test throughout: refuse rather than guess. A wrong KPI gets acted on; a missing one
gets investigated.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pytest

from app.business_logic.context import BusinessContext
from app.business_logic.exceptions import CurrencyMismatchError, MissingDataError, ValidationError
from app.business_logic.results import BusinessResult, BusinessResults, ResultStatus
from app.business_logic.shared.dates import DateRange
from app.business_logic.shared.formatting import (
    UNDEFINED,
    format_delta,
    format_money,
    format_percentage,
    format_ratio,
)
from app.business_logic.validation import (
    require_currency,
    require_fields,
    require_no_duplicates,
    require_non_negative,
    require_within_period,
    warn_if_empty,
    warn_if_partial_period,
)

JUNE = DateRange(date(2026, 6, 1), date(2026, 6, 30))


def _context(**kwargs: object) -> BusinessContext:
    defaults: dict[str, object] = {"period": JUNE, "currency": "INR"}
    defaults.update(kwargs)
    return BusinessContext(**defaults)  # type: ignore[arg-type]


@dataclass
class _Row:
    revenue: Decimal | None = Decimal("10")
    currency: str | None = "INR"


# --------------------------------------------------------------------------- require_*
def test_require_fields_names_what_is_missing() -> None:
    require_fields(_Row(), ["revenue", "currency"], context="fact_orders")
    with pytest.raises(MissingDataError, match="missing required field\\(s\\) revenue"):
        require_fields(_Row(revenue=None), ["revenue"], context="fact_orders")


def test_require_currency_refuses_foreign_amounts() -> None:
    require_currency(_context(), ["INR", "INR"], name="net_revenue")
    with pytest.raises(CurrencyMismatchError, match="data is in USD"):
        require_currency(_context(), ["INR", "USD"], name="net_revenue")


def test_require_within_period_catches_the_wrong_window() -> None:
    """The commonest silent reporting error: rows loaded for a different period."""
    require_within_period(_context(), [date(2026, 6, 15)], name="net_revenue")
    with pytest.raises(ValidationError, match="fall outside 2026-06-01..2026-06-30"):
        require_within_period(_context(), [date(2026, 7, 1)], name="net_revenue")


def test_require_non_negative() -> None:
    require_non_negative(Decimal("0"), name="gross_revenue")
    with pytest.raises(ValidationError, match="non-negative"):
        require_non_negative(Decimal("-1"), name="gross_revenue")


def test_require_no_duplicates_prevents_double_counting() -> None:
    require_no_duplicates([1, 2, 3], name="orders")
    with pytest.raises(ValidationError, match="duplicate key"):
        require_no_duplicates([1, 2, 2], name="orders")


# --------------------------------------------------------------------------- warn_*
def test_warn_if_empty_is_a_footnote_not_a_refusal() -> None:
    assert warn_if_empty([], name="orders") == [
        "orders: no rows in this period; the value reflects an empty period."
    ]
    assert warn_if_empty([1], name="orders") == []


def test_warn_if_partial_period_flags_an_accruing_window() -> None:
    warnings = warn_if_partial_period(_context(), today=date(2026, 6, 15), name="revenue")
    assert warnings and "provisional" in warnings[0]
    assert warn_if_partial_period(_context(), today=date(2026, 7, 1), name="revenue") == []


# --------------------------------------------------------------------------- results
def test_result_usability_follows_status() -> None:
    assert BusinessResult(name="a", value=1).usable
    assert not BusinessResult(name="a", status=ResultStatus.FAILED).usable
    assert not BusinessResult(name="a", status=ResultStatus.SKIPPED).usable


def test_results_value_shields_callers_from_broken_numbers() -> None:
    results = BusinessResults(
        results={
            "good": BusinessResult(name="good", value=Decimal("5")),
            "bad": BusinessResult(name="bad", value=Decimal("999"), status=ResultStatus.FAILED),
        }
    )

    assert results.value("good") == Decimal("5")
    assert results.value("bad") is None, "a known-wrong value must never be handed out"
    assert results.value("bad", default=Decimal("0")) == Decimal("0")
    assert results.value("absent", default="n/a") == "n/a"


def test_results_partition_by_status() -> None:
    results = BusinessResults(
        results={
            "a": BusinessResult(name="a"),
            "b": BusinessResult(name="b", status=ResultStatus.FAILED),
            "c": BusinessResult(name="c", status=ResultStatus.SKIPPED),
        }
    )

    assert [r.name for r in results.succeeded] == ["a"]
    assert [r.name for r in results.failed] == ["b"]
    assert [r.name for r in results.skipped] == ["c"]
    assert not results.ok
    assert len(results) == 3
    assert "a" in results


def test_results_ok_only_when_everything_succeeded() -> None:
    assert BusinessResults(results={"a": BusinessResult(name="a")}).ok


# --------------------------------------------------------------------------- formatting
def test_formatters_render_undefined_consistently() -> None:
    """The dashboard and the report must render an undefined value identically."""
    assert format_money(None) == UNDEFINED
    assert format_percentage(None) == UNDEFINED
    assert format_ratio(None) == UNDEFINED
    assert format_delta(None) == UNDEFINED


def test_formatters_render_values() -> None:
    assert format_money(Decimal("1234567.891"), currency="INR") == "INR 1,234,567.89"
    assert format_percentage(Decimal("12.345")) == "12.3%"
    assert format_ratio(Decimal("4.2")) == "4.20x"
    assert format_delta(Decimal("12.3")) == "+12.3%", "the sign must survive a copy/paste"
    assert format_delta(Decimal("-12.3")) == "-12.3%"
