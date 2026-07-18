"""The calculator contract — what every KPI implements.

A calculator is a pure function of a :class:`~app.business_logic.context.BusinessContext` dressed as a
class. It declares its name, what it depends on, and what it is; the engine does the rest.

Two rules the design enforces rather than requests:

* **A calculator cannot reach another calculator.** There is no registry handle, no engine reference,
  no imports between calculators. The only way to use another KPI is to declare it in
  :meth:`dependencies` and read it via ``context.dependency(name)``. That is what makes the graph
  real: if it isn't declared, it cannot be ordered, so it cannot be read.
* **A calculator cannot fetch.** No session, no repository. Data arrives on the context or not at all.

:class:`MetricKind` exists to make ``ARCHITECTURE.md §5``'s rule visible in the type system rather
than only in prose: a ``RATIO`` KPI declares its additive inputs as dependencies and divides their
totals. There is no supported path for averaging a ratio across sub-periods, which is precisely the
mistake this codebase already paid for once.
"""

from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from app.business_logic.context import BusinessContext

#: What a calculator returns: a Decimal, an int, a mapping, a breakdown — the engine does not care.
ValueT = TypeVar("ValueT")


class MetricKind(enum.Enum):
    """How a metric may legitimately be aggregated.

    Declaring this is not decoration — it is the contract a reviewer checks. Summing an ``ADDITIVE``
    metric across days is correct; summing a ``RATIO`` is never correct, and averaging one is the bug
    ``ARCHITECTURE.md §5`` exists to prevent.
    """

    #: Safe to sum across any grain (revenue, spend, orders, clicks).
    ADDITIVE = "additive"
    #: Must be derived from summed totals (ROAS, AOV, CTR, refund rate). Never summed, never averaged.
    RATIO = "ratio"
    #: A period-over-period delta (WoW revenue growth). Derived from two additive totals.
    DELTA = "delta"
    #: A point-in-time reading that cannot be summed over time (inventory on hand).
    SNAPSHOT = "snapshot"
    #: Anything else — a breakdown, a matrix, a list.
    COMPOSITE = "composite"


@dataclass(frozen=True, slots=True)
class CalculatorMetadata:
    """Static description of a KPI: what it is, not what it currently equals."""

    kind: MetricKind
    description: str
    #: "INR", "%", "x", "orders" — how to read the number.
    unit: str | None = None
    #: True when a rising value is good. Not inferable: revenue up is good, refund rate up is not.
    higher_is_better: bool | None = None
    #: Anything domain-specific a caller may want (definition link, owner, caveats).
    extra: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "description": self.description,
            "unit": self.unit,
            "higher_is_better": self.higher_is_better,
            **dict(self.extra),
        }


class BaseCalculator(ABC, Generic[ValueT]):
    """Base class for every KPI calculator.

    Subclasses implement :meth:`calculate` and :meth:`metadata`, set :attr:`name`, and optionally
    declare :meth:`dependencies` and :meth:`validate`.
    """

    #: Stable KPI identity — the key in the registry, in dependency declarations, and in API output.
    #: Renaming one is a breaking change to every consumer, so treat it as a public contract.
    name: str

    def __init__(self) -> None:
        if not getattr(self, "name", None):
            raise ValueError(f"{type(self).__name__} must define a non-empty 'name'.")

    # ------------------------------------------------------------------ contract
    def dependencies(self) -> Sequence[str]:
        """Names of the KPIs this one needs. Default: none.

        The engine guarantees every declared dependency has already run and succeeded before
        :meth:`calculate` is called — a dependent is skipped rather than fed a broken input.
        """
        return ()

    def validate(self, context: BusinessContext) -> Sequence[str]:
        """Check the context *before* calculating; return warnings.

        Raise :class:`~app.business_logic.exceptions.ValidationError` for anything that makes the
        number untrustworthy — that is a refusal, and the engine records the KPI as failed. Return
        strings for anything worth a footnote but not a refusal; they ride along on the result.

        Default: no checks, no warnings.
        """
        return ()

    @abstractmethod
    def calculate(self, context: BusinessContext) -> ValueT:
        """Compute the value. Pure: same context in, same value out.

        Read dependencies with ``context.dependency("other_kpi")``. Do not fetch, do not mutate the
        context, do not call another calculator directly.
        """

    @abstractmethod
    def metadata(self) -> CalculatorMetadata:
        """Static description of this KPI (kind, unit, direction)."""

    # ------------------------------------------------------------------ helpers
    def describe(self) -> dict[str, Any]:
        """Registry-facing summary: identity, dependencies, and metadata — no value."""
        return {
            "name": self.name,
            "dependencies": list(self.dependencies()),
            "class": type(self).__name__,
            **self.metadata().to_dict(),
        }

    def __repr__(self) -> str:
        return f"<{type(self).__name__} name={self.name!r}>"
