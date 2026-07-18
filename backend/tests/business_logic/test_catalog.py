"""Tests for MetricCatalog — lookup, ordering, grouping, and the boundary it must not cross.

The catalogue's job is to answer "what exists and how is it shown". The frozen
``CalculatorRegistry`` answers "what runs and in what order". These tests pin the first and, just as
importantly, pin that the second has not been re-implemented here.
"""

from __future__ import annotations

import pytest

from app.business_logic.calculator import MetricKind
from app.business_logic.definitions import (
    CATALOG,
    DuplicateDefinitionError,
    MetricCatalog,
    MetricCategory,
    MetricDefinition,
    MetricFormat,
    MetricUnit,
    UnknownDefinitionError,
    Visibility,
)


def definition(name: str, **overrides: object) -> MetricDefinition:
    params: dict[str, object] = {
        "name": name,
        "display_name": name.replace("_", " ").title(),
        "description": f"The {name} metric.",
        "category": MetricCategory.REVENUE,
        "kind": MetricKind.ADDITIVE,
        "unit": MetricUnit.CURRENCY,
        "format": MetricFormat.CURRENCY,
    }
    params.update(overrides)
    return MetricDefinition(**params)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- registration
def test_register_and_get_round_trip() -> None:
    catalog = MetricCatalog()
    gross = catalog.register(definition("gross_revenue"))

    assert catalog.get("gross_revenue") is gross
    assert catalog.has("gross_revenue")
    assert "gross_revenue" in catalog
    assert len(catalog) == 1


def test_constructor_accepts_definitions() -> None:
    catalog = MetricCatalog([definition("gross_revenue"), definition("orders")])
    assert len(catalog) == 2


def test_a_repeated_name_is_rejected_rather_than_shadowed() -> None:
    """One name, one meaning: silently replacing a definition changes numbers nobody re-reviewed."""
    catalog = MetricCatalog([definition("gross_revenue")])

    with pytest.raises(DuplicateDefinitionError, match="already defined"):
        catalog.register(definition("gross_revenue", display_name="Gross Sales"))


def test_unknown_name_says_what_it_does_know() -> None:
    catalog = MetricCatalog([definition("gross_revenue")])

    with pytest.raises(UnknownDefinitionError, match="Known: gross_revenue"):
        catalog.get("groos_revenue")


def test_unknown_name_on_an_empty_catalogue_is_still_legible() -> None:
    with pytest.raises(UnknownDefinitionError, match=r"catalogue is empty"):
        MetricCatalog().get("anything")


# --------------------------------------------------------------------------- ordering
def test_all_sorts_by_category_then_display_order_then_name() -> None:
    """Sorted once here so every dashboard and report shows the same order."""
    catalog = MetricCatalog(
        [
            definition("orders", category=MetricCategory.ORDERS, unit=MetricUnit.COUNT,
                       format=MetricFormat.INTEGER, display_order=10),
            definition("net_revenue", display_order=20),
            definition("gross_revenue", display_order=10),
            definition("aov", category=MetricCategory.ORDERS, display_order=20),
        ]
    )

    assert catalog.names() == ("orders", "aov", "gross_revenue", "net_revenue")


def test_equal_display_order_falls_back_to_name_for_stability() -> None:
    catalog = MetricCatalog([definition("zeta"), definition("alpha")])
    assert catalog.names() == ("alpha", "zeta")


def test_iteration_follows_render_order() -> None:
    catalog = MetricCatalog([definition("net_revenue", display_order=20), definition("gross_revenue")])
    assert [d.name for d in catalog] == ["gross_revenue", "net_revenue"]


# --------------------------------------------------------------------------- filtering
def test_by_category_selects_one_group() -> None:
    catalog = MetricCatalog(
        [
            definition("gross_revenue"),
            definition("orders", category=MetricCategory.ORDERS, unit=MetricUnit.COUNT,
                       format=MetricFormat.INTEGER),
        ]
    )

    assert [d.name for d in catalog.by_category(MetricCategory.REVENUE)] == ["gross_revenue"]
    assert [d.name for d in catalog.by_category(MetricCategory.CUSTOMERS)] == []


def test_visible_hides_the_intermediates() -> None:
    """A KPI that exists only to feed another should not reach a CEO summary."""
    catalog = MetricCatalog(
        [
            definition("net_revenue"),
            definition("gross_revenue", visibility=Visibility.HIDDEN),
            definition("debug_margin", visibility=Visibility.INTERNAL),
        ]
    )

    assert [d.name for d in catalog.visible()] == ["net_revenue"]
    assert [d.name for d in catalog.visible(Visibility.HIDDEN)] == ["gross_revenue"]
    assert [d.name for d in catalog.visible(Visibility.INTERNAL)] == ["debug_margin"]


def test_grouped_returns_the_shape_a_dashboard_wants() -> None:
    catalog = MetricCatalog(
        [
            definition("gross_revenue"),
            definition("net_revenue", display_order=20),
            definition("orders", category=MetricCategory.ORDERS, unit=MetricUnit.COUNT,
                       format=MetricFormat.INTEGER),
        ]
    )

    groups = catalog.grouped()

    assert set(groups) == {"revenue", "orders"}
    assert [d.name for d in groups["revenue"]] == ["gross_revenue", "net_revenue"]


def test_to_dict_list_is_a_metadata_endpoint_body() -> None:
    catalog = MetricCatalog([definition("gross_revenue")])

    payload = catalog.to_dict_list()

    assert payload[0]["name"] == "gross_revenue"
    assert payload[0]["format"] == "currency"


# --------------------------------------------------------------------------- hygiene
def test_unknown_dependencies_catches_a_dangling_reference() -> None:
    catalog = MetricCatalog(
        [definition("net_revenue", dependencies=("gross_revenue", "refund_amount"))]
    )

    assert catalog.unknown_dependencies() == {"net_revenue": ("gross_revenue", "refund_amount")}


def test_unknown_dependencies_is_quiet_once_the_graph_is_complete() -> None:
    catalog = MetricCatalog(
        [
            definition("gross_revenue"),
            definition("refund_amount"),
            definition("net_revenue", dependencies=("gross_revenue", "refund_amount")),
        ]
    )

    assert catalog.unknown_dependencies() == {}


# --------------------------------------------------------------------------- boundaries
def test_the_catalogue_does_not_resolve_execution_order() -> None:
    """Ordering, instantiation and cycle detection belong to the frozen CalculatorRegistry.

    If this ever fails, someone has started building a second engine inside the metadata layer, and
    the two will eventually disagree about what runs.
    """
    forbidden = {"execution_order", "resolve", "order", "topological", "instantiate", "run"}
    assert forbidden.isdisjoint(dir(MetricCatalog))


def test_the_project_catalogue_starts_empty_and_consistent() -> None:
    """6B populates it; until then it must at least be self-consistent."""
    assert CATALOG.unknown_dependencies() == {}
    assert len(CATALOG) == 0
