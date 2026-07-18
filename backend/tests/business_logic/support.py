"""Example calculators used to prove the KPI framework.

These live in the test suite rather than in ``app/business_logic/calculators/`` on purpose. Milestone
6A ships no KPI formulas, and a placeholder shipped in production code is a liability: it looks
registerable, and "gross_revenue returns 42" is exactly the kind of stub that survives into a report.
The architecture is proven here instead, and 6B fills the (currently empty) domain packages with real
calculators.

They are deliberately trivial — the framework is what is under test, not arithmetic.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from app.business_logic.calculator import BaseCalculator, CalculatorMetadata, MetricKind
from app.business_logic.context import BusinessContext
from app.business_logic.exceptions import ValidationError
from app.business_logic.shared.percentages import safe_ratio


class ConstantCalculator(BaseCalculator[Decimal]):
    """A root KPI: no dependencies, returns what it was built with."""

    def __init__(self, name: str, value: Decimal, *, kind: MetricKind = MetricKind.ADDITIVE) -> None:
        self.name = name
        self._value = value
        self._kind = kind
        super().__init__()

    def calculate(self, context: BusinessContext) -> Decimal:
        return self._value

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=self._kind, description=f"constant {self.name}", unit="INR")


class SumCalculator(BaseCalculator[Decimal]):
    """An additive KPI composed from other additive KPIs."""

    def __init__(self, name: str, dependencies: Sequence[str]) -> None:
        self.name = name
        self._dependencies = tuple(dependencies)
        super().__init__()

    def dependencies(self) -> Sequence[str]:
        return self._dependencies

    def calculate(self, context: BusinessContext) -> Decimal:
        return sum(
            (Decimal(context.dependency(d)) for d in self._dependencies), start=Decimal("0")
        )

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(
            kind=MetricKind.ADDITIVE, description=f"sum of {', '.join(self._dependencies)}"
        )


class RatioCalculator(BaseCalculator[Decimal | None]):
    """A ratio KPI — derived from two *totals*, which is the only sanctioned way (§5)."""

    def __init__(self, name: str, numerator: str, denominator: str) -> None:
        self.name = name
        self._numerator = numerator
        self._denominator = denominator
        super().__init__()

    def dependencies(self) -> Sequence[str]:
        return (self._numerator, self._denominator)

    def calculate(self, context: BusinessContext) -> Decimal | None:
        return safe_ratio(
            Decimal(context.dependency(self._numerator)),
            Decimal(context.dependency(self._denominator)),
        )

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(
            kind=MetricKind.RATIO,
            description=f"{self._numerator} / {self._denominator}",
            unit="x",
            higher_is_better=True,
        )


class ExplodingCalculator(BaseCalculator[Any]):
    """Raises during calculate — proves one failure cannot end a run."""

    def __init__(self, name: str, *, dependencies: Sequence[str] = ()) -> None:
        self.name = name
        self._dependencies = tuple(dependencies)
        super().__init__()

    def dependencies(self) -> Sequence[str]:
        return self._dependencies

    def calculate(self, context: BusinessContext) -> Any:
        raise RuntimeError("calculator exploded")

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=MetricKind.ADDITIVE, description="always raises")


class InvalidCalculator(BaseCalculator[Any]):
    """Refuses in validate() — proves a KPI is never computed from data it cannot trust."""

    def __init__(self, name: str, message: str = "context is unfit") -> None:
        self.name = name
        self._message = message
        super().__init__()

    def validate(self, context: BusinessContext) -> Sequence[str]:
        raise ValidationError(self._message, calculator=self.name)

    def calculate(self, context: BusinessContext) -> Any:  # pragma: no cover - never reached
        raise AssertionError("calculate() must not run when validate() refuses")

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=MetricKind.ADDITIVE, description="always invalid")


class WarningCalculator(BaseCalculator[Decimal]):
    """Succeeds but attaches a footnote — a warning must not suppress the value."""

    name = "warned"

    def validate(self, context: BusinessContext) -> Sequence[str]:
        return ("period is still accruing",)

    def calculate(self, context: BusinessContext) -> Decimal:
        return Decimal("1")

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=MetricKind.ADDITIVE, description="warns but works")


class CountingCalculator(BaseCalculator[int]):
    """Counts its own invocations — proves the per-run cache computes a shared KPI once."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.calls = 0
        super().__init__()

    def calculate(self, context: BusinessContext) -> int:
        self.calls += 1
        return self.calls

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=MetricKind.ADDITIVE, description="counts calls")


class UndeclaredDependencyCalculator(BaseCalculator[Any]):
    """Reads a KPI it never declared — proves the context refuses rather than returning None."""

    name = "undeclared_reader"

    def calculate(self, context: BusinessContext) -> Any:
        return context.dependency("never_declared")

    def metadata(self) -> CalculatorMetadata:
        return CalculatorMetadata(kind=MetricKind.ADDITIVE, description="reads what it never asked for")
