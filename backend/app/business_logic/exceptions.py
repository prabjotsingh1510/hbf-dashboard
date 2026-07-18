"""Business-logic exception hierarchy (framework-agnostic).

Mirrors the split ADR-009 established for the data layer: these subclass plain ``Exception`` and
import nothing from FastAPI, SQLAlchemy, or the repository layer, so the KPI engine runs unchanged in
a web request, a scheduled report job, a CLI, or a test. If one ever reaches an HTTP request the
catch-all handler in ``core/exceptions.py`` still renders it as a 500 envelope.

Two families, deliberately distinct:

* :class:`CalculationError` and friends — *this KPI* could not be produced. The engine captures these
  into a failed :class:`~app.business_logic.results.BusinessResult` and carries on.
* :class:`RegistryError` and friends — the *graph itself* is broken (a cycle, a missing dependency, a
  duplicate name). These are programming errors, surfaced loudly at resolution time, before anything
  is calculated.
"""

from __future__ import annotations

from typing import Any


class BusinessLogicError(Exception):
    """Base class for every error raised by the business-logic layer."""

    def __init__(self, message: str, *, detail: Any | None = None) -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


# --------------------------------------------------------------------------- graph / wiring
class RegistryError(BusinessLogicError):
    """The calculator registry was misused or holds an unusable graph."""


class DuplicateCalculatorError(RegistryError):
    """Two calculators claim the same name.

    A KPI name is its identity across the API, the reports, and every dependency declaration, so a
    duplicate is always a bug rather than an override.
    """


class UnknownCalculatorError(RegistryError):
    """A calculator was requested, or declared as a dependency, but is not registered."""


class CircularDependencyError(RegistryError):
    """A dependency cycle makes an execution order impossible.

    ``cycle`` lists the names involved, in order, so the message names the loop rather than just
    reporting that one exists.
    """

    def __init__(self, cycle: list[str]) -> None:
        self.cycle = cycle
        super().__init__(
            "Circular KPI dependency: " + " -> ".join(cycle),
            detail={"cycle": cycle},
        )


# --------------------------------------------------------------------------- calculation
class CalculationError(BusinessLogicError):
    """A calculator failed to produce its value."""

    def __init__(self, message: str, *, calculator: str | None = None, detail: Any = None) -> None:
        self.calculator = calculator
        super().__init__(message, detail=detail)


class ValidationError(CalculationError):
    """The context is unfit for this calculator (missing data, currency/date mismatch, ...).

    Raised *before* any arithmetic, so a KPI is never computed from data it cannot trust.
    """


class DependencyError(CalculationError):
    """A calculator asked for a dependency's value that is unavailable.

    Usually means the dependency failed or was skipped — the engine already marks dependents as
    skipped, so seeing this normally indicates a calculator reading an undeclared dependency.
    """


class MissingDataError(ValidationError):
    """The context carries no data for what this calculator needs."""


class CurrencyMismatchError(ValidationError):
    """Amounts in more than one currency were about to be combined.

    Summing mixed currencies produces a number that looks right and is meaningless, so this is a hard
    failure rather than a warning.
    """
