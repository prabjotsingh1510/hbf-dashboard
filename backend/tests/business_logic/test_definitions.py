"""Tests for MetricDefinition — the canonical description of a KPI.

Two things are worth pinning here. First, that a self-contradicting definition dies at construction:
these are module-level constants, so "wrong" should mean "import fails", not "the dashboard renders
nonsense next Tuesday". Second, that the projection onto 6A's frozen ``CalculatorMetadata`` is exact
— that adapter is the entire integration, and if it drifts the two metadata stories diverge silently.
"""

from __future__ import annotations

import json

import pytest

from app.business_logic.calculator import CalculatorMetadata, MetricKind
from app.business_logic.definitions import (
    InvalidDefinitionError,
    MetricCategory,
    MetricDefinition,
    MetricFormat,
    MetricUnit,
    TrendDirection,
    Visibility,
    unknown_dependencies,
)


def make_definition(**overrides: object) -> MetricDefinition:
    """A valid definition; override one field to test that field."""
    params: dict[str, object] = {
        "name": "net_revenue",
        "display_name": "Net Revenue",
        "description": "Revenue from completed orders after completed refunds.",
        "category": MetricCategory.REVENUE,
        "kind": MetricKind.ADDITIVE,
        "unit": MetricUnit.CURRENCY,
        "format": MetricFormat.CURRENCY,
    }
    params.update(overrides)
    return MetricDefinition(**params)  # type: ignore[arg-type]


# --------------------------------------------------------------------------- construction
def test_a_valid_definition_keeps_its_defaults() -> None:
    definition = make_definition()

    assert definition.precision == 2
    assert definition.version == 1
    assert definition.visibility is Visibility.PUBLIC
    assert definition.trend_direction is TrendDirection.NEUTRAL
    assert definition.dependencies == ()
    assert definition.is_derived() is False


def test_definitions_cannot_be_reassigned() -> None:
    """They are shared module constants: mutating one would edit every reader's copy."""
    definition = make_definition()
    with pytest.raises(AttributeError):
        definition.display_name = "Something else"  # type: ignore[misc]


def test_extra_cannot_be_mutated_through_the_back_door() -> None:
    """`frozen=True` only stops reassignment; the dict inside would still be shared and writable."""
    definition = make_definition(extra={"owner": "finance"})

    with pytest.raises(TypeError):
        definition.extra["owner"] = "growth"  # type: ignore[index]


def test_extra_is_copied_so_the_caller_cannot_mutate_it_later() -> None:
    source = {"owner": "finance"}
    definition = make_definition(extra=source)

    source["owner"] = "growth"  # the caller still holds their dict

    assert definition.extra["owner"] == "finance"


def test_definitions_compare_by_value() -> None:
    assert make_definition() == make_definition()
    assert make_definition() != make_definition(version=2)


@pytest.mark.parametrize("name", ["Net Revenue", "netRevenue", "net-revenue", "1_revenue", ""])
def test_internal_name_must_be_snake_case(name: str) -> None:
    """The name is a dict key, a JSON field, and a dependency reference — not a label."""
    with pytest.raises(InvalidDefinitionError, match="snake_case"):
        make_definition(name=name)


def test_display_name_and_description_are_required() -> None:
    with pytest.raises(InvalidDefinitionError, match="display_name"):
        make_definition(display_name="   ")
    with pytest.raises(InvalidDefinitionError, match="description"):
        make_definition(description="")


@pytest.mark.parametrize("precision", [-1, 7])
def test_precision_must_be_sane(precision: int) -> None:
    with pytest.raises(InvalidDefinitionError, match="precision"):
        make_definition(precision=precision)


def test_version_starts_at_one() -> None:
    with pytest.raises(InvalidDefinitionError, match="version"):
        make_definition(version=0)


def test_format_must_suit_the_unit() -> None:
    """Catches the copy-paste that renders a customer count with a currency symbol."""
    with pytest.raises(InvalidDefinitionError, match="count but formats as currency"):
        make_definition(unit=MetricUnit.COUNT, format=MetricFormat.CURRENCY)


@pytest.mark.parametrize(
    ("unit", "format_"),
    [
        (MetricUnit.CURRENCY, MetricFormat.CURRENCY),
        (MetricUnit.CURRENCY, MetricFormat.CURRENCY_COMPACT),
        (MetricUnit.PERCENT, MetricFormat.PERCENTAGE),
        (MetricUnit.COUNT, MetricFormat.INTEGER),
        (MetricUnit.RATIO, MetricFormat.MULTIPLIER),
        (MetricUnit.RATIO, MetricFormat.DECIMAL),
        (MetricUnit.DAYS, MetricFormat.INTEGER),
    ],
)
def test_every_unit_accepts_its_sensible_formats(unit: MetricUnit, format_: MetricFormat) -> None:
    assert make_definition(unit=unit, format=format_).format is format_


def test_a_metric_cannot_depend_on_itself() -> None:
    with pytest.raises(InvalidDefinitionError, match="itself"):
        make_definition(dependencies=("net_revenue",))


def test_duplicate_dependencies_are_rejected() -> None:
    with pytest.raises(InvalidDefinitionError, match="twice"):
        make_definition(dependencies=("gross_revenue", "gross_revenue"))


# --------------------------------------------------------------------------- projection onto 6A
def test_projection_onto_calculator_metadata_is_exact() -> None:
    """This adapter is the whole integration with the frozen engine contract."""
    definition = make_definition(
        kind=MetricKind.RATIO,
        unit=MetricUnit.PERCENT,
        format=MetricFormat.PERCENTAGE,
        trend_direction=TrendDirection.DOWN_IS_GOOD,
        version=3,
        name="refund_rate",
        display_name="Refund Rate",
        description="Refunds as a share of gross revenue.",
    )

    metadata = definition.to_calculator_metadata()

    assert isinstance(metadata, CalculatorMetadata)
    assert metadata.kind is MetricKind.RATIO
    assert metadata.description == "Refunds as a share of gross revenue."
    assert metadata.unit == "percent"
    assert metadata.higher_is_better is False
    # Provenance rides along, so a rendered number can be traced to the definition that produced it.
    assert metadata.extra == {"definition": "refund_rate", "definition_version": 3}


@pytest.mark.parametrize(
    ("direction", "expected"),
    [
        (TrendDirection.UP_IS_GOOD, True),
        (TrendDirection.DOWN_IS_GOOD, False),
        (TrendDirection.NEUTRAL, None),
    ],
)
def test_trend_direction_maps_onto_higher_is_better(
    direction: TrendDirection, expected: bool | None
) -> None:
    """6A models this as a tri-state bool; the definition models it as intent. Keep them aligned."""
    metadata = make_definition(trend_direction=direction).to_calculator_metadata()
    assert metadata.higher_is_better is expected


def test_projected_metadata_survives_6a_serialisation() -> None:
    """The engine calls to_dict() on metadata; a definition-backed one must not break it."""
    payload = make_definition().to_calculator_metadata().to_dict()

    assert payload["kind"] == "additive"
    assert payload["unit"] == "currency"
    assert payload["definition"] == "net_revenue"


# --------------------------------------------------------------------------- serialisation
def test_to_dict_is_json_native_and_complete() -> None:
    """A renderer must be able to draw the KPI from this alone — no enums, no Decimals."""
    definition = make_definition(
        trend_direction=TrendDirection.UP_IS_GOOD,
        visibility=Visibility.INTERNAL,
        display_order=20,
        dependencies=("gross_revenue", "refund_amount"),
        version=2,
        business_notes="Excludes cancelled and fraudulent orders.",
        tags=("executive", "north_star"),
    )

    payload = definition.to_dict()

    assert payload == {
        "name": "net_revenue",
        "display_name": "Net Revenue",
        "description": "Revenue from completed orders after completed refunds.",
        "category": "revenue",
        "kind": "additive",
        "unit": "currency",
        "format": "currency",
        "precision": 2,
        "trend_direction": "up_is_good",
        "visibility": "internal",
        "display_order": 20,
        "dependencies": ["gross_revenue", "refund_amount"],
        "version": 2,
        "business_notes": "Excludes cancelled and fraudulent orders.",
        "tags": ["executive", "north_star"],
    }
    # It must cross an API boundary unchanged: enums and tuples would not survive json.dumps.
    assert json.loads(json.dumps(payload)) == payload


def test_to_dict_carries_extra_through() -> None:
    payload = make_definition(extra={"owner": "finance"}).to_dict()
    assert payload["owner"] == "finance"


def test_is_derived_distinguishes_facts_from_formulas() -> None:
    assert make_definition().is_derived() is False
    assert make_definition(dependencies=("gross_revenue",)).is_derived() is True


# --------------------------------------------------------------------------- hygiene helper
def test_unknown_dependencies_finds_a_typo() -> None:
    gross = make_definition(name="gross_revenue", display_name="Gross Revenue")
    net = make_definition(dependencies=("gross_revenu", "refund_amount"))  # typo + genuinely absent

    assert unknown_dependencies([gross, net]) == {"net_revenue": ("gross_revenu", "refund_amount")}


def test_unknown_dependencies_is_quiet_when_the_graph_resolves() -> None:
    gross = make_definition(name="gross_revenue", display_name="Gross Revenue")
    refunds = make_definition(name="refund_amount", display_name="Refund Amount")
    net = make_definition(dependencies=("gross_revenue", "refund_amount"))

    assert unknown_dependencies([gross, refunds, net]) == {}
