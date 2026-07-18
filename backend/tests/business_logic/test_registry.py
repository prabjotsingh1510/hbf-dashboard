"""Tests for CalculatorRegistry — identity, lazy construction, and the dependency graph."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.business_logic.exceptions import (
    CircularDependencyError,
    DuplicateCalculatorError,
    UnknownCalculatorError,
)
from app.business_logic.registry import CalculatorRegistry
from tests.business_logic.support import ConstantCalculator, CountingCalculator, SumCalculator


def _registry() -> CalculatorRegistry:
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("gross", Decimal("100")), name="gross")
    registry.register(lambda: ConstantCalculator("refunds", Decimal("10")), name="refunds")
    registry.register(lambda: SumCalculator("net", ["gross", "refunds"]), name="net")
    return registry


def test_registers_and_lists_calculators() -> None:
    registry = _registry()
    assert registry.names == ["gross", "net", "refunds"]
    assert "net" in registry
    assert len(registry) == 3


def test_duplicate_name_is_refused() -> None:
    """A KPI name is its identity across the API, reports, and every dependency declaration."""
    registry = _registry()
    with pytest.raises(DuplicateCalculatorError, match="already registered"):
        registry.register(lambda: ConstantCalculator("net", Decimal("1")), name="net")


def test_unknown_calculator_is_reported_with_what_is_available() -> None:
    registry = _registry()
    with pytest.raises(UnknownCalculatorError, match="No KPI named 'nope'"):
        registry.get("nope")
    with pytest.raises(UnknownCalculatorError, match="Available: gross, net, refunds"):
        registry.resolve(["nope"])


def test_instantiation_is_lazy_and_cached() -> None:
    """Registering must not construct: a registry is built at import, long before any request."""
    built: list[str] = []

    def factory() -> ConstantCalculator:
        built.append("built")
        return ConstantCalculator("lazy", Decimal("1"))

    registry = CalculatorRegistry()
    registry.register(factory, name="lazy")
    assert built == [], "registration must not construct the calculator"

    first = registry.get("lazy")
    second = registry.get("lazy")
    assert built == ["built"], "constructed once"
    assert first is second, "and reused thereafter"


def test_resolve_puts_dependencies_before_dependents() -> None:
    order = _registry().resolve(["net"])
    assert order.index("gross") < order.index("net")
    assert order.index("refunds") < order.index("net")
    assert order[-1] == "net"


def test_resolve_pulls_in_transitive_dependencies_not_requested() -> None:
    """Asking for one KPI must bring everything it needs, or it cannot be computed."""
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("a", Decimal("1")), name="a")
    registry.register(lambda: SumCalculator("b", ["a"]), name="b")
    registry.register(lambda: SumCalculator("c", ["b"]), name="c")

    assert registry.resolve(["c"]) == ["a", "b", "c"]


def test_resolve_defaults_to_everything_registered() -> None:
    assert sorted(_registry().resolve()) == ["gross", "net", "refunds"]


def test_resolve_is_deterministic() -> None:
    """Two runs must produce the same order, or a diff of two runs means nothing."""
    registry = _registry()
    assert registry.resolve(["net"]) == registry.resolve(["net"])


def test_a_shared_dependency_appears_once() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("shared", Decimal("1")), name="shared")
    registry.register(lambda: SumCalculator("left", ["shared"]), name="left")
    registry.register(lambda: SumCalculator("right", ["shared"]), name="right")

    order = registry.resolve(["left", "right"])

    assert order.count("shared") == 1
    assert order.index("shared") == 0


def test_direct_cycle_is_detected_and_named() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: SumCalculator("a", ["b"]), name="a")
    registry.register(lambda: SumCalculator("b", ["a"]), name="b")

    with pytest.raises(CircularDependencyError) as excinfo:
        registry.resolve(["a"])

    assert excinfo.value.cycle == ["a", "b", "a"], "the message must name the loop, not just exist"
    assert "a -> b -> a" in str(excinfo.value)


def test_indirect_cycle_is_detected() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: SumCalculator("a", ["b"]), name="a")
    registry.register(lambda: SumCalculator("b", ["c"]), name="b")
    registry.register(lambda: SumCalculator("c", ["a"]), name="c")

    with pytest.raises(CircularDependencyError) as excinfo:
        registry.resolve(["a"])

    assert excinfo.value.cycle == ["a", "b", "c", "a"]


def test_self_dependency_is_a_cycle() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: SumCalculator("a", ["a"]), name="a")

    with pytest.raises(CircularDependencyError) as excinfo:
        registry.resolve(["a"])

    assert excinfo.value.cycle == ["a", "a"]


def test_dependency_on_an_unregistered_kpi_names_who_wanted_it() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: SumCalculator("net", ["ghost"]), name="net")

    with pytest.raises(UnknownCalculatorError, match="'net' depends on 'ghost'"):
        registry.resolve(["net"])


def test_dependency_depth_measures_the_longest_chain() -> None:
    registry = CalculatorRegistry()
    registry.register(lambda: ConstantCalculator("a", Decimal("1")), name="a")
    registry.register(lambda: SumCalculator("b", ["a"]), name="b")
    registry.register(lambda: SumCalculator("c", ["b"]), name="c")

    assert registry.dependency_depth(["a"]) == 1
    assert registry.dependency_depth(["c"]) == 3


def test_describe_all_exposes_the_catalogue() -> None:
    described = {entry["name"]: entry for entry in _registry().describe_all()}
    assert described["net"]["dependencies"] == ["gross", "refunds"]
    assert described["gross"]["kind"] == "additive"
    assert described["gross"]["unit"] == "INR"
    assert described["net"]["class"] == "SumCalculator"


def test_unregister_removes_the_calculator_and_its_instance() -> None:
    registry = CalculatorRegistry()
    calculator = CountingCalculator("temp")
    registry.register(lambda: calculator, name="temp")
    registry.get("temp")

    registry.unregister("temp")

    assert "temp" not in registry
    with pytest.raises(UnknownCalculatorError):
        registry.get("temp")


def test_register_all_returns_every_name() -> None:
    from tests.business_logic.support import UndeclaredDependencyCalculator, WarningCalculator

    registry = CalculatorRegistry()
    names = registry.register_all([WarningCalculator, UndeclaredDependencyCalculator])

    assert names == ["warned", "undeclared_reader"]
    assert registry.names == ["undeclared_reader", "warned"]


def test_name_is_taken_from_the_class_attribute_when_not_given() -> None:
    from tests.business_logic.support import WarningCalculator

    registry = CalculatorRegistry()
    assert registry.register(WarningCalculator) == "warned"
    assert registry.names == ["warned"]
