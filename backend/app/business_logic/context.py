"""The immutable input every calculator receives.

A calculator is given exactly one argument — a :class:`BusinessContext` — and can reach nothing else.
No session, no repository, no HTTP request, no clock. That is what makes a KPI reproducible: the same
context always yields the same number, in a request, in a scheduled report, or in a test.

**The analytics data is passed in, not fetched.** Loading is the caller's job (an API endpoint or the
report generator); the business-logic layer only computes. This is the boundary that keeps ADR-004's
promise practical — the dashboard and the weekly report can hand the same context to the same
calculators and cannot diverge.

**Immutability is enforced, not merely declared.** The dataclass is frozen *and* the mappings are
wrapped in ``MappingProxyType``, because a frozen dataclass holding a plain ``dict`` is still mutable
through that dict — one calculator could otherwise reach in and change what a later one sees.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType
from typing import Any

from app.business_logic.exceptions import DependencyError, MissingDataError
from app.business_logic.shared.dates import DateRange

#: Marker for "this calculator asked for a dependency that produced no value".
_MISSING = object()


@dataclass(frozen=True, slots=True)
class AnalyticsData:
    """The cleaned facts a calculation reads.

    Rows come from the ``analytics`` schema only — never ``raw`` (``ARCHITECTURE.md §3``: dashboards
    and reports never read raw). They are plain sequences and must be **fully loaded** before they get
    here: a calculator touching a lazy relationship would emit SQL from a layer that is supposed to
    have none, and would explode outright on a detached instance.

    Typed as ``Sequence[Any]`` rather than against the ORM classes deliberately — it keeps this layer
    free of a SQLAlchemy import, lets 6B's calculators be tested against plain stubs, and leaves the
    door open to feeding these from a query result rather than ORM instances.
    """

    orders: Sequence[Any] = ()
    products: Sequence[Any] = ()
    customers: Sequence[Any] = ()
    marketing: Sequence[Any] = ()

    def require(self, name: str) -> Sequence[Any]:
        """Return a non-empty dataset or raise, so a KPI never reports 0 for "nothing was loaded".

        An empty period and an unloaded one are different facts; silently returning zero for the
        second is how a dashboard reports a catastrophe that never happened.
        """
        dataset: Sequence[Any] | None = getattr(self, name, None)
        if dataset is None:
            raise MissingDataError(f"AnalyticsData has no dataset named {name!r}.")
        if len(dataset) == 0:
            raise MissingDataError(
                f"AnalyticsData.{name} is empty; the caller loaded no rows for this period."
            )
        return dataset

    def is_empty(self) -> bool:
        return not (self.orders or self.products or self.customers or self.marketing)


@dataclass(frozen=True, slots=True)
class BusinessContext:
    """Everything a calculator is allowed to know."""

    period: DateRange
    currency: str
    data: AnalyticsData = field(default_factory=AnalyticsData)
    #: The period this one is compared against. Defaults to nothing: a growth calculator must declare
    #: that it needs a comparison rather than silently inventing one.
    comparison: DateRange | None = None
    #: Marketplace slug to scope to (``None`` = all channels).
    marketplace: str | None = None
    filters: Mapping[str, Any] = field(default_factory=dict)
    config: Mapping[str, Any] = field(default_factory=dict)
    #: Dependency values, injected by the engine — never set by hand. See :meth:`with_dependencies`.
    dependencies: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Freeze the mappings themselves; `frozen=True` only stops rebinding the attribute.
        object.__setattr__(self, "filters", MappingProxyType(dict(self.filters)))
        object.__setattr__(self, "config", MappingProxyType(dict(self.config)))
        object.__setattr__(self, "dependencies", MappingProxyType(dict(self.dependencies)))

    # ------------------------------------------------------------------ dependency access
    def dependency(self, name: str) -> Any:
        """The value produced by a declared dependency.

        Raises rather than returning ``None`` when absent: a missing dependency means the calculator
        read something it never declared (so the engine could not order it correctly), and a silent
        ``None`` would turn that wiring bug into a wrong number.
        """
        value = self.dependencies.get(name, _MISSING)
        if value is _MISSING:
            raise DependencyError(
                f"No value for dependency {name!r}. Declare it in dependencies() — the engine only "
                f"injects what a calculator declares.",
                detail={"requested": name, "available": sorted(self.dependencies)},
            )
        return value

    def with_dependencies(self, values: Mapping[str, Any]) -> BusinessContext:
        """A copy carrying resolved dependency values. Used by the engine, per calculator.

        Returns a new context rather than mutating: two calculators must never be able to observe
        each other's injected values.
        """
        return replace(self, dependencies=dict(values))

    def for_comparison(self) -> BusinessContext:
        """The same context shifted onto the comparison period.

        How a growth calculator reuses an existing calculator over the prior period instead of
        reimplementing it — the two numbers being compared are then produced by identical code.
        """
        if self.comparison is None:
            raise MissingDataError(
                "This context has no comparison period; a period-over-period KPI needs one."
            )
        return replace(self, period=self.comparison, comparison=None, dependencies={})

    def describe(self) -> dict[str, Any]:
        """A small, log-safe summary (no data rows)."""
        return {
            "period": str(self.period),
            "comparison": str(self.comparison) if self.comparison else None,
            "currency": self.currency,
            "marketplace": self.marketplace,
            "filters": dict(self.filters),
        }
