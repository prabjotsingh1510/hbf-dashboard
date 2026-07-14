"""Value objects describing the outcome of ingestion work.

``SyncStatistics`` counts what happened, ``SyncResult`` is one entity's outcome, and ``SyncSummary``
aggregates a whole connector run. These are plain dataclasses (runtime bookkeeping, not persistence)
with ``to_dict`` for structured logging.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.db.enums import SyncStatus


@dataclass
class SyncStatistics:
    """Mutable counters accumulated while a job runs."""

    records_processed: int = 0
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    errors: int = 0

    def add_processed(self, count: int = 1) -> None:
        self.records_processed += count

    def add_inserted(self, count: int = 1) -> None:
        self.inserted += count

    def add_updated(self, count: int = 1) -> None:
        self.updated += count

    def add_skipped(self, count: int = 1) -> None:
        self.skipped += count

    def add_errors(self, count: int = 1) -> None:
        self.errors += count

    def merge(self, other: SyncStatistics) -> None:
        """Fold another statistics object's counters into this one."""
        self.records_processed += other.records_processed
        self.inserted += other.inserted
        self.updated += other.updated
        self.skipped += other.skipped
        self.errors += other.errors

    def to_dict(self) -> dict[str, int]:
        return {
            "records_processed": self.records_processed,
            "inserted": self.inserted,
            "updated": self.updated,
            "skipped": self.skipped,
            "errors": self.errors,
        }


@dataclass
class SyncResult:
    """The outcome of syncing a single entity (e.g. Shopify "orders")."""

    entity: str
    status: SyncStatus
    statistics: SyncStatistics = field(default_factory=SyncStatistics)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_message: str | None = None
    etl_run_id: int | None = None

    @property
    def duration_seconds(self) -> float | None:
        """Wall-clock duration, if both timestamps are set."""
        if self.started_at is None or self.finished_at is None:
            return None
        return (self.finished_at - self.started_at).total_seconds()

    @property
    def succeeded(self) -> bool:
        return self.status is SyncStatus.SUCCESS

    def to_dict(self) -> dict[str, object]:
        return {
            "entity": self.entity,
            "status": self.status.value,
            "statistics": self.statistics.to_dict(),
            "duration_seconds": self.duration_seconds,
            "error_message": self.error_message,
            "etl_run_id": self.etl_run_id,
        }


@dataclass
class SyncSummary:
    """Aggregated outcome of a full connector run (many entity results)."""

    source: str
    results: list[SyncResult] = field(default_factory=list)

    def add(self, result: SyncResult) -> None:
        self.results.append(result)

    @property
    def status(self) -> SyncStatus:
        """SUCCESS if all entities succeeded, FAILED if all failed, PARTIAL if mixed."""
        if not self.results:
            return SyncStatus.SUCCESS
        statuses = {result.status for result in self.results}
        if statuses == {SyncStatus.SUCCESS}:
            return SyncStatus.SUCCESS
        if statuses == {SyncStatus.FAILED}:
            return SyncStatus.FAILED
        return SyncStatus.PARTIAL

    @property
    def totals(self) -> SyncStatistics:
        """Combined statistics across all entity results."""
        combined = SyncStatistics()
        for result in self.results:
            combined.merge(result.statistics)
        return combined

    def to_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "status": self.status.value,
            "totals": self.totals.to_dict(),
            "results": [result.to_dict() for result in self.results],
        }
