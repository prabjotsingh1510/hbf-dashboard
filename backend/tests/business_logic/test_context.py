"""Tests for BusinessContext, AnalyticsData, and the shared primitives.

The context's job is to be the *only* thing a calculator can see, and to be genuinely immutable while
doing it.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.business_logic.context import AnalyticsData, BusinessContext
from app.business_logic.exceptions import (
    BusinessLogicError,
    CurrencyMismatchError,
    DependencyError,
    MissingDataError,
)
from app.business_logic.shared.dates import DateRange, last_n_days
from app.business_logic.shared.growth import absolute_change, growth_rate, is_improvement
from app.business_logic.shared.money import quantize_money, require_single_currency, sum_money
from app.business_logic.shared.percentages import percentage, safe_ratio

JUNE = DateRange(date(2026, 6, 1), date(2026, 6, 30))


def _context(**kwargs: object) -> BusinessContext:
    defaults: dict[str, object] = {"period": JUNE, "currency": "INR"}
    defaults.update(kwargs)
    return BusinessContext(**defaults)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- context
def test_context_is_frozen() -> None:
    context = _context()
    with pytest.raises(Exception):  # noqa: B017 - dataclasses raise FrozenInstanceError
        context.currency = "USD"  # type: ignore[misc]


def test_mappings_are_immutable_not_merely_frozen() -> None:
    """A frozen dataclass holding a plain dict is still mutable through that dict."""
    filters = {"marketplace": "shopify"}
    context = _context(filters=filters)

    with pytest.raises(TypeError):
        context.filters["marketplace"] = "amazon"  # type: ignore[index]

    filters["marketplace"] = "amazon"
    assert context.filters["marketplace"] == "shopify", "the context copied, it did not alias"


def test_dependency_returns_injected_values() -> None:
    context = _context().with_dependencies({"gross": Decimal("10")})
    assert context.dependency("gross") == Decimal("10")


def test_dependency_refuses_what_was_never_injected() -> None:
    with pytest.raises(DependencyError, match="Declare it in dependencies"):
        _context().dependency("ghost")


def test_with_dependencies_does_not_mutate_the_original() -> None:
    """Two calculators must never observe each other's injected values."""
    base = _context()
    scoped = base.with_dependencies({"a": 1})

    assert dict(base.dependencies) == {}
    assert dict(scoped.dependencies) == {"a": 1}
    assert scoped.period is base.period


def test_for_comparison_shifts_onto_the_previous_period() -> None:
    context = _context(comparison=JUNE.previous())
    previous = context.for_comparison()

    assert previous.period == JUNE.previous()
    assert previous.comparison is None, "no infinite regress"
    assert previous.currency == context.currency


def test_for_comparison_refuses_without_a_comparison_period() -> None:
    with pytest.raises(MissingDataError, match="no comparison period"):
        _context().for_comparison()


def test_describe_is_log_safe() -> None:
    context = _context(marketplace="shopify", data=AnalyticsData(orders=[object()] * 500))
    described = context.describe()

    assert described["period"] == "2026-06-01..2026-06-30"
    assert described["marketplace"] == "shopify"
    assert "data" not in described, "500 rows must never land in a log line"


# --------------------------------------------------------------------------- analytics data
def test_require_returns_a_loaded_dataset() -> None:
    data = AnalyticsData(orders=[1, 2, 3])
    assert data.require("orders") == [1, 2, 3]


def test_require_distinguishes_empty_from_unloaded() -> None:
    """A KPI must never report 0 because nobody loaded the rows."""
    with pytest.raises(MissingDataError, match="loaded no rows"):
        AnalyticsData().require("orders")


def test_require_rejects_an_unknown_dataset() -> None:
    with pytest.raises(MissingDataError, match="no dataset named"):
        AnalyticsData().require("nonsense")


def test_is_empty() -> None:
    assert AnalyticsData().is_empty()
    assert not AnalyticsData(orders=[1]).is_empty()


# --------------------------------------------------------------------------- dates
def test_date_range_is_inclusive() -> None:
    assert DateRange(date(2026, 6, 1), date(2026, 6, 30)).days == 30
    assert DateRange(date(2026, 6, 1), date(2026, 6, 1)).days == 1, "a single day is 1, not 0"


def test_date_range_rejects_an_inverted_period() -> None:
    with pytest.raises(BusinessLogicError, match="is after end"):
        DateRange(date(2026, 6, 30), date(2026, 6, 1))


def test_previous_period_has_equal_length_and_does_not_overlap() -> None:
    previous = JUNE.previous()
    assert previous.days == JUNE.days, "comparing 31 days with 28 would report a calendar artefact"
    assert previous.end == date(2026, 5, 31)
    assert not previous.overlaps(JUNE)


def test_contains_and_iter_days() -> None:
    week = DateRange(date(2026, 6, 1), date(2026, 6, 7))
    assert week.contains(date(2026, 6, 4))
    assert not week.contains(date(2026, 6, 8))
    assert len(list(week.iter_days())) == 7


def test_last_n_days_requires_an_explicit_today() -> None:
    """A KPI that reads the clock is untestable; the caller decides what 'now' means."""
    window = last_n_days(30, today=date(2026, 6, 30))
    assert window.days == 30
    assert window.end == date(2026, 6, 30)
    assert window.start == date(2026, 6, 1)


def test_last_n_days_rejects_a_meaningless_window() -> None:
    with pytest.raises(BusinessLogicError, match="n >= 1"):
        last_n_days(0, today=date(2026, 6, 30))


# --------------------------------------------------------------------------- money
def test_money_rounds_half_up_not_bankers() -> None:
    """0.005 must become 0.01 — banker's rounding is right for stats and wrong for money."""
    assert quantize_money(Decimal("0.005")) == Decimal("0.01")
    assert quantize_money(Decimal("2.675")) == Decimal("2.68")


def test_sum_money_treats_none_as_absent() -> None:
    assert sum_money([Decimal("1.10"), None, Decimal("2.20")]) == Decimal("3.30")
    assert sum_money([]) == Decimal("0")


def test_require_single_currency_refuses_to_mix() -> None:
    assert require_single_currency(["INR", "INR"], context="revenue") == "INR"
    with pytest.raises(CurrencyMismatchError, match="Refusing to combine 2 currencies"):
        require_single_currency(["INR", "USD"], context="revenue")


def test_require_single_currency_refuses_nothing_at_all() -> None:
    with pytest.raises(CurrencyMismatchError, match="No currency present"):
        require_single_currency([], context="revenue")


# --------------------------------------------------------------------------- ratios & growth
def test_safe_ratio_returns_none_rather_than_inventing_zero() -> None:
    """'No orders, so AOV is undefined' and 'AOV is 0' are different facts."""
    assert safe_ratio(Decimal("10"), Decimal("4")) == Decimal("2.5")
    assert safe_ratio(Decimal("10"), Decimal("0")) is None


def test_percentage_handles_a_zero_whole() -> None:
    assert percentage(Decimal("25"), Decimal("200")) == Decimal("12.5")
    assert percentage(Decimal("25"), Decimal("0")) is None


def test_growth_rate_is_undefined_from_a_zero_baseline() -> None:
    """0 -> 50,000 has no meaningful percentage; +100%, +inf and 0% are all lies."""
    assert growth_rate(Decimal("150"), Decimal("100")) == Decimal("50")
    assert growth_rate(Decimal("50"), Decimal("100")) == Decimal("-50")
    assert growth_rate(Decimal("50000"), Decimal("0")) is None
    assert growth_rate(Decimal("10"), Decimal("-5")) is None, "a negative baseline inverts meaning"


def test_absolute_change_is_always_defined() -> None:
    assert absolute_change(Decimal("50000"), Decimal("0")) == Decimal("50000")


def test_is_improvement_needs_an_explicit_direction() -> None:
    assert is_improvement(Decimal("10"), Decimal("5"))
    assert not is_improvement(Decimal("10"), Decimal("5"), higher_is_better=False)
    assert is_improvement(Decimal("2"), Decimal("5"), higher_is_better=False), "refund rate falling"
