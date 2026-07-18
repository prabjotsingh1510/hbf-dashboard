"""Tests for BusinessLogicEngine — execution, caching, failure isolation, metrics."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.business_logic.context import BusinessContext
from app.business_logic.engine import BusinessLogicEngine
from app.business_logic.exceptions import CircularDependencyError, UnknownCalculatorError
from app.business_logic.registry import CalculatorRegistry
from app.business_logic.results import ResultStatus
from app.business_logic.shared.dates import DateRange
from tests.business_logic.support import (
    ConstantCalculator,
    CountingCalculator,
    ExplodingCalculator,
    InvalidCalculator,
    RatioCalculator,
    SumCalculator,
    UndeclaredDependencyCalculator,
    WarningCalculator,
)


def _context() -> BusinessContext:
    return BusinessContext(
        period=DateRange(date(2026, 6, 1), date(2026, 6, 30)),
        currency="INR",
    )


def _engine(registry: CalculatorRegistry) -> BusinessLogicEngine:
    return BusinessLogicEngine(registry)


def _basic_registry() -> CalculatorRegistry:
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("gross", Decimal("1000")), name="gross")
    registry.register(lambda: ConstantCalculator("refunds", Decimal("250")), name="refunds")
    registry.register(lambda: SumCalculator("total", ["gross", "refunds"]), name="total")
    return registry


def test_runs_in_dependency_order_and_returns_values() -> None:
    results = _engine(_basic_registry()).run(_context())

    assert results.execution_order.index("gross") < results.execution_order.index("total")
    assert results.value("gross") == Decimal("1000")
    assert results.value("total") == Decimal("1250")
    assert results.ok


def test_dependency_values_reach_the_dependent() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("num", Decimal("500")), name="num")
    registry.register(lambda: ConstantCalculator("den", Decimal("250")), name="den")
    registry.register(lambda: RatioCalculator("roas", "num", "den"), name="roas")

    results = _engine(registry).run(_context(), ["roas"])

    assert results.value("roas") == Decimal("2")
    assert results["roas"].dependencies == ("num", "den")
    assert results["roas"].metadata["kind"] == "ratio"


def test_only_requested_kpis_and_their_dependencies_run() -> None:
    registry = _basic_registry()
    registry.register(lambda: ConstantCalculator("unrelated", Decimal("7")), name="unrelated")

    results = _engine(registry).run(_context(), ["total"])

    assert "unrelated" not in results
    assert set(results.execution_order) == {"gross", "refunds", "total"}


def test_a_shared_kpi_is_computed_once_per_run() -> None:
    """The per-run cache is what stops a KPI with five dependents being computed five times."""
    counter = CountingCalculator("shared")
    registry = CalculatorRegistry()
    registry.register(lambda: counter, name="shared")
    registry.register(lambda: SumCalculator("left", ["shared"]), name="left")
    registry.register(lambda: SumCalculator("right", ["shared"]), name="right")
    registry.register(lambda: SumCalculator("top", ["left", "right"]), name="top")

    results = _engine(registry).run(_context(), ["top"])

    assert counter.calls == 1, "computed once despite three dependents"
    assert results.value("top") == Decimal("2")


def test_cache_does_not_leak_between_runs() -> None:
    """Two runs may use different periods; reusing a value across them would be a wrong number."""
    counter = CountingCalculator("shared")
    registry = CalculatorRegistry()
    registry.register(lambda: counter, name="shared")
    engine = _engine(registry)

    engine.run(_context())
    engine.run(_context())

    assert counter.calls == 2, "each run recomputes; the cache is per-run by design"


def test_one_failure_does_not_end_the_run() -> None:
    registry = _basic_registry()
    registry.register(lambda: ExplodingCalculator("broken"), name="broken")

    results = _engine(registry).run(_context())

    assert results["broken"].status is ResultStatus.FAILED
    assert "calculator exploded" in results["broken"].errors[0]
    assert results.value("total") == Decimal("1250"), "unrelated KPIs still computed"
    assert not results.ok


def test_dependents_of_a_failure_are_skipped_not_failed() -> None:
    """SKIPPED vs FAILED matters: it stops someone debugging the wrong KPI."""
    registry = CalculatorRegistry()
    registry.register(lambda: ExplodingCalculator("broken"), name="broken")
    registry.register(lambda: SumCalculator("dependent", ["broken"]), name="dependent")

    results = _engine(registry).run(_context(), ["dependent"])

    assert results["broken"].status is ResultStatus.FAILED
    assert results["dependent"].status is ResultStatus.SKIPPED
    assert "did not produce a usable value" in results["dependent"].errors[0]


def test_skips_cascade_through_the_graph() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: ExplodingCalculator("root"), name="root")
    registry.register(lambda: SumCalculator("middle", ["root"]), name="middle")
    registry.register(lambda: SumCalculator("top", ["middle"]), name="top")

    results = _engine(registry).run(_context(), ["top"])

    assert results["root"].status is ResultStatus.FAILED
    assert results["middle"].status is ResultStatus.SKIPPED
    assert results["top"].status is ResultStatus.SKIPPED


def test_a_failed_kpi_does_not_hand_out_a_value() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: ExplodingCalculator("broken"), name="broken")

    results = _engine(registry).run(_context())

    assert results.value("broken", default="fallback") == "fallback"
    assert results["broken"].usable is False


def test_validation_refusal_marks_the_kpi_failed_without_calculating() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: InvalidCalculator("unfit", "currency mismatch"), name="unfit")

    results = _engine(registry).run(_context())

    assert results["unfit"].status is ResultStatus.FAILED
    assert "currency mismatch" in results["unfit"].errors[0]


def test_warnings_ride_along_with_a_successful_value() -> None:
    registry = CalculatorRegistry()
    registry.register(WarningCalculator)

    results = _engine(registry).run(_context())

    assert results["warned"].status is ResultStatus.SUCCESS
    assert results.value("warned") == Decimal("1")
    assert results["warned"].warnings == ("period is still accruing",)


def test_reading_an_undeclared_dependency_fails_loudly() -> None:
    """Undeclared means unordered; a silent None would turn a wiring bug into a wrong number."""
    registry = CalculatorRegistry()
    registry.register(UndeclaredDependencyCalculator)

    results = _engine(registry).run(_context())

    assert results["undeclared_reader"].status is ResultStatus.FAILED
    assert "never_declared" in results["undeclared_reader"].errors[0]


def test_a_broken_graph_raises_before_anything_is_computed() -> None:
    """A cycle is a programming error; half-answering would be worse than refusing."""
    counter = CountingCalculator("safe")
    registry = CalculatorRegistry()
    registry.register(lambda: counter, name="safe")
    registry.register(lambda: SumCalculator("a", ["b"]), name="a")
    registry.register(lambda: SumCalculator("b", ["a"]), name="b")

    with pytest.raises(CircularDependencyError):
        _engine(registry).run(_context())
    assert counter.calls == 0, "nothing ran"


def test_unknown_requested_kpi_raises() -> None:
    with pytest.raises(UnknownCalculatorError):
        _engine(_basic_registry()).run(_context(), ["nope"])


def test_metrics_report_the_run() -> None:
    registry = _basic_registry()
    registry.register(lambda: ExplodingCalculator("broken"), name="broken")
    registry.register(lambda: SumCalculator("dependent", ["broken"]), name="dependent")

    results = _engine(registry).run(_context())
    metrics = results.metrics

    assert metrics["calculators_total"] == 5
    assert metrics["calculators_succeeded"] == 3
    assert metrics["calculators_failed"] == 1
    assert metrics["calculators_skipped"] == 1
    assert metrics["dependency_depth"] == 2
    assert metrics["duration_seconds"] >= 0
    assert metrics["slowest"] is not None


def test_cache_metrics_count_dependency_reuse() -> None:
    results = _engine(_basic_registry()).run(_context(), ["total"])

    # 3 calculators computed (misses); `total` read 2 dependencies from the cache (hits).
    assert results.metrics["cache_misses"] == 3
    assert results.metrics["cache_hits"] == 2
    assert results.metrics["cache_hit_rate"] == pytest.approx(2 / 5)


def test_a_lone_root_kpi_has_nothing_to_reuse() -> None:
    """One computation is one miss and no hits — a real 0.0, not an absent rate."""
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("solo", Decimal("1")), name="solo")

    results = _engine(registry).run(_context())

    assert results.metrics["cache_hits"] == 0
    assert results.metrics["cache_misses"] == 1
    assert results.metrics["cache_hit_rate"] == 0.0


def test_cache_hit_rate_is_none_when_the_cache_was_never_consulted() -> None:
    """None, not 0.0 — 'no lookups at all' and 'every lookup missed' are different facts."""
    results = _engine(_basic_registry()).run(_context(), [])

    assert results.metrics["calculators_total"] == 0
    assert results.metrics["cache_hits"] == 0
    assert results.metrics["cache_misses"] == 0
    assert results.metrics["cache_hit_rate"] is None
    assert results.ok, "an empty request is a valid, successful no-op"


def test_results_carry_provenance() -> None:
    results = _engine(_basic_registry()).run(_context(), ["total"])
    result = results["total"]

    assert result.source == "SumCalculator", "a number must be traceable to its formula"
    assert result.dependencies == ("gross", "refunds")
    assert result.duration_seconds >= 0


def test_results_serialize() -> None:
    payload = _engine(_basic_registry()).run(_context(), ["total"]).to_dict()

    assert payload["ok"] is True
    assert payload["execution_order"][-1] == "total"
    assert payload["results"]["total"]["status"] == "success"
    assert payload["metrics"]["calculators_total"] == 3
