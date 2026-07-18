"""Business-logic layer — the single source of truth for every KPI.

KPIs are always COMPUTED from analytics fact tables and never stored (ADR-004). The API and the
weekly report generator both call this layer, so the numbers can never diverge.

The layer is a small framework, not a pile of formulas:

* :class:`BusinessContext` — the immutable input a calculator receives. Data is passed in; nothing is
  fetched here.
* :class:`BaseCalculator` — one KPI. Declares its name, dependencies, and metadata; computes a value.
* :class:`CalculatorRegistry` — what exists, and the execution order derived from the dependency
  graph. Order is never hand-maintained.
* :class:`BusinessLogicEngine` — runs the order, caches per run, isolates failures, collects metrics.
* :class:`BusinessResults` — the values, plus why any of them are missing.

It imports no FastAPI, no SQLAlchemy, and no repository: the same code runs in a request, a scheduled
report, a CLI, or a test. See ``docs/BUSINESS_LOGIC_ARCHITECTURE.md``.

Milestone 6A builds the architecture only — the real calculators land in 6B under
:mod:`app.business_logic.calculators`.
"""

from app.business_logic.calculator import BaseCalculator, CalculatorMetadata, MetricKind
from app.business_logic.context import AnalyticsData, BusinessContext
from app.business_logic.engine import BusinessLogicEngine
from app.business_logic.exceptions import (
    BusinessLogicError,
    CalculationError,
    CircularDependencyError,
    CurrencyMismatchError,
    DependencyError,
    DuplicateCalculatorError,
    MissingDataError,
    RegistryError,
    UnknownCalculatorError,
    ValidationError,
)
from app.business_logic.metrics import EngineMetrics
from app.business_logic.registry import CalculatorRegistry
from app.business_logic.results import BusinessResult, BusinessResults, ResultStatus
from app.business_logic.shared.dates import DateRange

__all__ = [
    "AnalyticsData",
    "BaseCalculator",
    "BusinessContext",
    "BusinessLogicEngine",
    "BusinessLogicError",
    "BusinessResult",
    "BusinessResults",
    "CalculationError",
    "CalculatorMetadata",
    "CalculatorRegistry",
    "CircularDependencyError",
    "CurrencyMismatchError",
    "DateRange",
    "DependencyError",
    "DuplicateCalculatorError",
    "EngineMetrics",
    "MetricKind",
    "MissingDataError",
    "RegistryError",
    "ResultStatus",
    "UnknownCalculatorError",
    "ValidationError",
]
