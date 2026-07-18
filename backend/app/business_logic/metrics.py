"""Execution metrics for an engine run.

Deliberately cheap: counters and a wall clock. The engine is on the dashboard's request path, so
instrumentation that costs more than the work it measures is a bug.

**Memory is not measured.** ``tracemalloc`` is the only accurate way to do it in-process and it slows
every allocation enough to distort the timings collected here — paying that on a live request to
report a number nobody acts on is a bad trade. If a KPI is ever suspected of holding too much, profile
it directly rather than taxing every run forever. (``ARCHITECTURE.md`` asked for this "if lightweight";
it isn't.)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class EngineMetrics:
    """Counters for one :class:`~app.business_logic.engine.BusinessLogicEngine` run."""

    calculators_total: int = 0
    calculators_succeeded: int = 0
    calculators_failed: int = 0
    calculators_skipped: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    dependency_depth: int = 0
    duration_seconds: float = 0.0
    #: Per-KPI wall time, for finding the slow one without a profiler.
    durations: dict[str, float] = field(default_factory=dict)

    def record(self, name: str, duration: float) -> None:
        self.durations[name] = duration

    @property
    def cache_hit_rate(self) -> float | None:
        """Hits / (hits + misses), or ``None`` when the cache was never consulted.

        ``None`` rather than 0.0 — "no lookups" and "every lookup missed" are different, and the
        second is the one worth investigating.
        """
        lookups = self.cache_hits + self.cache_misses
        if lookups == 0:
            return None
        return self.cache_hits / lookups

    @property
    def slowest(self) -> tuple[str, float] | None:
        if not self.durations:
            return None
        name = max(self.durations, key=lambda key: self.durations[key])
        return name, self.durations[name]

    def to_dict(self) -> dict[str, Any]:
        slowest = self.slowest
        return {
            "calculators_total": self.calculators_total,
            "calculators_succeeded": self.calculators_succeeded,
            "calculators_failed": self.calculators_failed,
            "calculators_skipped": self.calculators_skipped,
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "cache_hit_rate": self.cache_hit_rate,
            "dependency_depth": self.dependency_depth,
            "duration_seconds": round(self.duration_seconds, 6),
            "slowest": {"name": slowest[0], "seconds": round(slowest[1], 6)} if slowest else None,
        }
