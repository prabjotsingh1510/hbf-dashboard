"""What a calculation returns.

:class:`BusinessResult` is one KPI's outcome; :class:`BusinessResults` is a whole engine run.

The status vocabulary matters more than it looks. ``FAILED`` and ``SKIPPED`` are kept apart because
they mean different things to whoever reads the dashboard: *this KPI broke* versus *this KPI was never
attempted, because something it depends on broke*. Collapsing them would send someone debugging AOV
when the actual fault is in revenue.

Likewise a successful result may carry ``warnings``: the number is trustworthy enough to show, but
something about it deserves a footnote (a partial period, an unusually large refund). Warnings never
change the value — they travel beside it.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any


class ResultStatus(enum.Enum):
    """The outcome of a single calculation."""

    SUCCESS = "success"
    #: The calculator raised. Its value is unusable; the engine carried on with the rest.
    FAILED = "failed"
    #: Never run, because a dependency failed or was skipped. Not this KPI's fault.
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class BusinessResult:
    """One KPI's value and everything worth knowing about how it got there."""

    name: str
    value: Any = None
    status: ResultStatus = ResultStatus.SUCCESS
    warnings: Sequence[str] = ()
    errors: Sequence[str] = ()
    duration_seconds: float = 0.0
    #: Static description of the KPI (unit, kind, ...) — see `CalculatorMetadata`.
    metadata: Mapping[str, Any] = field(default_factory=dict)
    #: The calculator class that produced it, for tracing a number back to its formula.
    source: str | None = None
    #: Dependency names whose values fed this result.
    dependencies: Sequence[str] = ()

    @property
    def succeeded(self) -> bool:
        return self.status is ResultStatus.SUCCESS

    @property
    def usable(self) -> bool:
        """Whether the value may be shown or fed to a dependent calculator."""
        return self.status is ResultStatus.SUCCESS

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "status": self.status.value,
            "warnings": list(self.warnings),
            "errors": list(self.errors),
            "duration_seconds": round(self.duration_seconds, 6),
            "metadata": dict(self.metadata),
            "source": self.source,
            "dependencies": list(self.dependencies),
        }


@dataclass(frozen=True, slots=True)
class BusinessResults:
    """Every KPI from one engine run, plus how the run went."""

    results: Mapping[str, BusinessResult] = field(default_factory=dict)
    #: Populated by the engine — see `EngineMetrics`.
    metrics: Mapping[str, Any] = field(default_factory=dict)
    #: Execution order actually used, for reproducing a run.
    execution_order: Sequence[str] = ()

    def __getitem__(self, name: str) -> BusinessResult:
        return self.results[name]

    def __contains__(self, name: str) -> bool:
        return name in self.results

    def __iter__(self) -> Any:
        return iter(self.results.values())

    def __len__(self) -> int:
        return len(self.results)

    def value(self, name: str, default: Any = None) -> Any:
        """The KPI's value, or ``default`` if it is absent or unusable.

        A failed KPI returns the default rather than its half-built value — a caller reaching for a
        number should never receive one that the engine already knows is wrong.
        """
        result = self.results.get(name)
        if result is None or not result.usable:
            return default
        return result.value

    @property
    def succeeded(self) -> Sequence[BusinessResult]:
        return [r for r in self.results.values() if r.status is ResultStatus.SUCCESS]

    @property
    def failed(self) -> Sequence[BusinessResult]:
        return [r for r in self.results.values() if r.status is ResultStatus.FAILED]

    @property
    def skipped(self) -> Sequence[BusinessResult]:
        return [r for r in self.results.values() if r.status is ResultStatus.SKIPPED]

    @property
    def ok(self) -> bool:
        """True when nothing failed or was skipped."""
        return not self.failed and not self.skipped

    def to_dict(self) -> dict[str, Any]:
        return {
            "results": {name: r.to_dict() for name, r in self.results.items()},
            "metrics": dict(self.metrics),
            "execution_order": list(self.execution_order),
            "ok": self.ok,
        }
