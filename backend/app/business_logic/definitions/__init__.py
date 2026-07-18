"""Metric definitions — the canonical description of every KPI.

A definition says what a KPI *means*; a calculator says how to compute it. This package holds the
first and knows nothing about the second: no context, no data, no arithmetic. Import it from a
dashboard, a report template, or a docs generator and nothing will be calculated.

The binding is one line in the calculator, and it is what keeps the two from drifting::

    from app.business_logic.definitions import MetricDefinition

    NET_REVENUE = MetricDefinition(
        name="net_revenue",
        display_name="Net Revenue",
        description="Revenue from completed orders after completed refunds.",
        category=MetricCategory.REVENUE,
        kind=MetricKind.ADDITIVE,
        unit=MetricUnit.CURRENCY,
        format=MetricFormat.CURRENCY,
        trend_direction=TrendDirection.UP_IS_GOOD,
        dependencies=("gross_revenue", "refund_amount"),
    )

    class NetRevenueCalculator(BaseCalculator[Decimal]):
        name = NET_REVENUE.name                      # one source for the key
        def dependencies(self):  return NET_REVENUE.dependencies
        def metadata(self):      return NET_REVENUE.to_calculator_metadata()
        def calculate(self, context): ...            # the only thing the calculator adds

Nothing in 6A changed to make that work. ``to_calculator_metadata()`` projects a definition onto the
frozen :class:`~app.business_logic.calculator.CalculatorMetadata` the engine already understands, so
the engine, the registry, and the base calculator are untouched.

:data:`~app.business_logic.definitions.catalog.CATALOG` is empty on purpose. A definition is only
canonical if it was authored with its formula in front of you — declaring ``dependencies`` before the
calculator exists is a guess wearing an authoritative label, which is the exact failure this layer is
meant to prevent. 6B fills it, one definition beside each calculator.

See ``docs/METRIC_DEFINITIONS_ARCHITECTURE.md``.
"""

from app.business_logic.definitions.catalog import CATALOG, MetricCatalog
from app.business_logic.definitions.definition import MetricDefinition, unknown_dependencies
from app.business_logic.definitions.enums import (
    MetricCategory,
    MetricFormat,
    MetricUnit,
    TrendDirection,
    Visibility,
)
from app.business_logic.definitions.exceptions import (
    DefinitionError,
    DuplicateDefinitionError,
    InvalidDefinitionError,
    UnknownDefinitionError,
)

__all__ = [
    "CATALOG",
    "DefinitionError",
    "DuplicateDefinitionError",
    "InvalidDefinitionError",
    "MetricCatalog",
    "MetricCategory",
    "MetricDefinition",
    "MetricFormat",
    "MetricUnit",
    "TrendDirection",
    "UnknownDefinitionError",
    "Visibility",
    "unknown_dependencies",
]
