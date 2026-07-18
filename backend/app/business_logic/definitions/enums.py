"""The vocabulary a metric definition is written in.

These enums are a closed set on purpose. A definition is consumed by things that cannot ask a
follow-up question — a dashboard deciding how to render a number, a report template choosing a
column, a future translation file keyed by category. Free-form strings in those positions turn into
``if metric.unit == "INR" ... elif metric.unit == "Rs"`` on the far side, so the vocabulary is fixed
here and extended deliberately.

Adding a member is additive and safe. Renaming one is a breaking change to every consumer that has
stored it, which is what :attr:`~app.business_logic.definitions.definition.MetricDefinition.version`
is for.
"""

from __future__ import annotations

import enum


class MetricCategory(enum.Enum):
    """Which part of the business a metric belongs to.

    Mirrors the packages under ``app/business_logic/calculators/`` so a definition and its calculator
    are always findable from each other, and so a dashboard can group KPIs without a lookup table.
    """

    REVENUE = "revenue"
    ORDERS = "orders"
    CUSTOMERS = "customers"
    REFUNDS = "refunds"
    MARKETING = "marketing"
    PROFITABILITY = "profitability"
    INVENTORY = "inventory"
    EXECUTIVE = "executive"


class MetricUnit(enum.Enum):
    """What the number *is* — its semantic quantity, not how it looks.

    ``CURRENCY`` deliberately does not name a currency. A definition describes a KPI for every store
    and every period; which currency a given number is in comes from
    :attr:`~app.business_logic.context.BusinessContext.currency` at calculation time. Baking "INR"
    into a definition would make the catalogue wrong the day a second marketplace is onboarded.
    """

    #: An amount of money. The currency code comes from the context, never from here.
    CURRENCY = "currency"
    #: A proportion already expressed out of 100 (a refund rate of 4.2 means 4.2%).
    PERCENT = "percent"
    #: A countable quantity (orders, customers).
    COUNT = "count"
    #: A dimensionless multiple (ROAS of 3.4 means 3.4x).
    RATIO = "ratio"
    #: A duration in whole days.
    DAYS = "days"

    @property
    def allowed_formats(self) -> frozenset[MetricFormat]:
        """Presentations that make sense for this unit.

        Enforced by :class:`MetricDefinition` so a copy-paste cannot produce a count rendered with a
        currency symbol. The pairing is close to one-to-one, which is the point: ``format`` exists to
        choose *between* sane renderings (compact vs full), not to contradict the unit.
        """
        return _ALLOWED_FORMATS[self]


class MetricFormat(enum.Enum):
    """How the number should be rendered.

    Distinct from :class:`MetricUnit` because one unit has several honest presentations: an executive
    summary wants ``₹12.5L``, a finance export wants ``₹1,250,000.00``. Same unit, same value,
    different audience.
    """

    #: 1250000 -> "₹12,50,000.00" (symbol from the context's currency, grouping from the locale).
    CURRENCY = "currency"
    #: 1250000 -> "₹12.5L" / "₹1.25M". For tiles where width matters more than precision.
    CURRENCY_COMPACT = "currency_compact"
    #: 4.2 -> "4.2%".
    PERCENTAGE = "percentage"
    #: 1432 -> "1,432".
    INTEGER = "integer"
    #: 3.42 -> "3.42".
    DECIMAL = "decimal"
    #: 3.42 -> "3.42x".
    MULTIPLIER = "multiplier"


_ALLOWED_FORMATS: dict[MetricUnit, frozenset[MetricFormat]] = {
    MetricUnit.CURRENCY: frozenset({MetricFormat.CURRENCY, MetricFormat.CURRENCY_COMPACT}),
    MetricUnit.PERCENT: frozenset({MetricFormat.PERCENTAGE}),
    MetricUnit.COUNT: frozenset({MetricFormat.INTEGER}),
    MetricUnit.RATIO: frozenset({MetricFormat.MULTIPLIER, MetricFormat.DECIMAL}),
    MetricUnit.DAYS: frozenset({MetricFormat.INTEGER, MetricFormat.DECIMAL}),
}


class TrendDirection(enum.Enum):
    """Whether a rising value is good news.

    Not inferable from the number: revenue up is good, refund rate up is not, and an AOV rising
    because cheap orders stopped converting is neither. Only a human knows, so a definition states it
    and a dashboard colours the arrow from it instead of guessing.
    """

    #: Up is good (revenue, orders, repeat purchase rate).
    UP_IS_GOOD = "up_is_good"
    #: Down is good (refund rate, CAC, cancellation rate).
    DOWN_IS_GOOD = "down_is_good"
    #: Direction carries no verdict (customer count on a seasonal week, AOV).
    NEUTRAL = "neutral"


class Visibility(enum.Enum):
    """Where a metric may surface.

    Some KPIs exist only to feed others. ``Gross revenue`` is a real number, but on a CEO summary it
    is noise next to net revenue — and an intermediate a formula needs is not automatically something
    a reader wants. Marking that here keeps the decision with the definition instead of scattering
    ``if name not in (...)`` across the dashboard and every report template.
    """

    #: Rendered on dashboards and in reports.
    PUBLIC = "public"
    #: Admin/debug surfaces only — real, but not for an executive audience.
    INTERNAL = "internal"
    #: Computed as an input to other KPIs; never rendered on its own.
    HIDDEN = "hidden"
