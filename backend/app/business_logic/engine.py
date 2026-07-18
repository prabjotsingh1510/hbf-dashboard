"""The KPI engine — resolves the graph, runs the calculators, returns the numbers.

    engine = BusinessLogicEngine(registry)
    results = engine.run(context, names=["net_revenue", "aov"])

What it guarantees:

* **Order is derived, never declared.** The caller asks for KPIs; the engine asks the registry for an
  order. Nobody hand-maintains a list, so nobody forgets to update it.
* **One failure does not end the run.** A calculator that raises becomes a FAILED result and the
  engine continues. Its dependents become SKIPPED — never fed a broken input, and never blamed for
  someone else's fault.
* **Each KPI runs at most once.** Results are cached per run, so a value shared by five dependents is
  computed once. The cache is per-run and dies with it: caching across contexts would serve one
  period's revenue for another's, which is the kind of bug that survives to a board deck.

It deliberately does not: fetch data, know about HTTP, or know what any KPI means.
"""

from __future__ import annotations

import time
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from loguru import logger

from app.business_logic.calculator import BaseCalculator
from app.business_logic.context import BusinessContext
from app.business_logic.exceptions import BusinessLogicError, ValidationError
from app.business_logic.metrics import EngineMetrics
from app.business_logic.registry import CalculatorRegistry
from app.business_logic.results import BusinessResult, BusinessResults, ResultStatus


class BusinessLogicEngine:
    """Executes registered calculators against one :class:`BusinessContext`."""

    def __init__(self, registry: CalculatorRegistry) -> None:
        self.registry = registry

    def run(
        self,
        context: BusinessContext,
        names: Iterable[str] | None = None,
    ) -> BusinessResults:
        """Compute ``names`` (default: everything registered) and their dependencies.

        Raises only if the *graph* is unusable (unknown KPI, cycle) — that is a wiring bug, and
        failing loudly before computing anything is the honest response. Once execution starts,
        individual failures are captured into results instead.
        """
        metrics = EngineMetrics()
        started = time.perf_counter()

        # Resolution happens before any calculation: a broken graph is a programming error, and
        # half-running one would produce a partial answer to a question we cannot actually answer.
        order = self.registry.resolve(names)
        metrics.calculators_total = len(order)
        metrics.dependency_depth = self.registry.dependency_depth(names)

        logger.debug("KPI run over {} — order: {}", context.period, " -> ".join(order))

        cache: dict[str, BusinessResult] = {}
        for name in order:
            cache[name] = self._execute_one(name, context, cache, metrics)

        metrics.duration_seconds = time.perf_counter() - started
        for result in cache.values():
            if result.status is ResultStatus.SUCCESS:
                metrics.calculators_succeeded += 1
            elif result.status is ResultStatus.FAILED:
                metrics.calculators_failed += 1
            else:
                metrics.calculators_skipped += 1

        if metrics.calculators_failed:
            logger.warning(
                "KPI run finished with {} failed and {} skipped of {}.",
                metrics.calculators_failed,
                metrics.calculators_skipped,
                metrics.calculators_total,
            )

        return BusinessResults(
            results=cache,
            metrics=metrics.to_dict(),
            execution_order=tuple(order),
        )

    # ------------------------------------------------------------------ internals
    def _execute_one(
        self,
        name: str,
        context: BusinessContext,
        cache: dict[str, BusinessResult],
        metrics: EngineMetrics,
    ) -> BusinessResult:
        """Run one calculator, capturing any failure into its result."""
        calculator = self.registry.get(name)
        dependencies = list(calculator.dependencies())

        unusable = [d for d in dependencies if not cache[d].usable]
        if unusable:
            # Skipped, not failed: this calculator never ran and is not at fault. Keeping the two
            # apart is what stops someone debugging AOV when revenue is the thing that broke.
            metrics.record(name, 0.0)
            return BusinessResult(
                name=name,
                status=ResultStatus.SKIPPED,
                errors=[f"dependency {d!r} did not produce a usable value" for d in unusable],
                metadata=self._safe_metadata(calculator),
                source=type(calculator).__name__,
                dependencies=tuple(dependencies),
            )

        # Every dependency already ran this pass — that is what the topological order buys us.
        metrics.cache_hits += len(dependencies)
        values: Mapping[str, Any] = {d: cache[d].value for d in dependencies}
        scoped = context.with_dependencies(values)

        started = time.perf_counter()
        try:
            warnings: Sequence[str] = calculator.validate(scoped) or ()
            value = calculator.calculate(scoped)
        except BusinessLogicError as exc:
            duration = time.perf_counter() - started
            metrics.record(name, duration)
            level = "debug" if isinstance(exc, ValidationError) else "error"
            getattr(logger, level)("KPI {!r} failed: {}", name, exc)
            return BusinessResult(
                name=name,
                status=ResultStatus.FAILED,
                errors=[str(exc)],
                duration_seconds=duration,
                metadata=self._safe_metadata(calculator),
                source=type(calculator).__name__,
                dependencies=tuple(dependencies),
            )
        except Exception as exc:  # noqa: BLE001 - a rogue calculator must not take down the run
            duration = time.perf_counter() - started
            metrics.record(name, duration)
            logger.opt(exception=exc).error("KPI {!r} raised an unexpected error.", name)
            return BusinessResult(
                name=name,
                status=ResultStatus.FAILED,
                errors=[f"{type(exc).__name__}: {exc}"],
                duration_seconds=duration,
                metadata=self._safe_metadata(calculator),
                source=type(calculator).__name__,
                dependencies=tuple(dependencies),
            )

        duration = time.perf_counter() - started
        metrics.cache_misses += 1
        metrics.record(name, duration)
        return BusinessResult(
            name=name,
            value=value,
            status=ResultStatus.SUCCESS,
            warnings=tuple(warnings),
            duration_seconds=duration,
            metadata=self._safe_metadata(calculator),
            source=type(calculator).__name__,
            dependencies=tuple(dependencies),
        )

    @staticmethod
    def _safe_metadata(calculator: BaseCalculator[Any]) -> Mapping[str, Any]:
        """Metadata must never be the reason a KPI fails — it is documentation, not arithmetic."""
        try:
            return calculator.metadata().to_dict()
        except Exception as exc:  # noqa: BLE001
            logger.warning("KPI {!r} has unreadable metadata: {}", calculator.name, exc)
            return {}
