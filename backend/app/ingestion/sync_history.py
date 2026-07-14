"""Reusable sync-history recording against ``system.etl_runs`` and ``system.api_sync_logs``.

Every connector records its runs through this recorder, so sync history is uniform and automatic.
These system tables are operational (not the immutable raw layer), so updating a run's status as it
progresses is expected. The recorder flushes but does not commit — callers control commit timing so
the RUNNING marker can be committed independently of the data transaction (see BaseIngestionJob).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.enums import SyncStatus
from app.db.models.system.api_sync_log import ApiSyncLog
from app.db.models.system.etl_run import EtlRun
from app.ingestion.results import SyncStatistics

# system.etl_runs.error_message is TEXT, but keep recorded errors bounded for sanity.
_MAX_ERROR_LENGTH = 4000


def _utcnow() -> datetime:
    return datetime.now(UTC)


class SyncHistoryRecorder:
    """Writes ETL run and per-API-call history rows for a session."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def start_run(self, source: str, run_type: str | None = None) -> EtlRun:
        """Create a RUNNING etl_runs row and return it (flushed so ``id`` is populated)."""
        run = EtlRun(
            source=source,
            run_type=run_type,
            status=SyncStatus.RUNNING,
            started_at=_utcnow(),
        )
        self._session.add(run)
        self._session.flush()
        return run

    def complete_run(
        self, run: EtlRun, statistics: SyncStatistics, *, status: SyncStatus = SyncStatus.SUCCESS
    ) -> EtlRun:
        """Mark a run finished and copy the final counters onto it."""
        run.status = status
        run.finished_at = _utcnow()
        run.rows_read = statistics.records_processed
        run.rows_written = statistics.inserted + statistics.updated
        self._session.flush()
        return run

    def fail_run(self, run: EtlRun, error: BaseException | str) -> EtlRun:
        """Mark a run FAILED and record the error message."""
        run.status = SyncStatus.FAILED
        run.finished_at = _utcnow()
        run.error_message = str(error)[:_MAX_ERROR_LENGTH]
        self._session.flush()
        return run

    def log_api_call(
        self,
        run: EtlRun,
        *,
        source: str,
        endpoint: str | None = None,
        http_status: int | None = None,
        status: SyncStatus = SyncStatus.SUCCESS,
        duration_ms: int | None = None,
        message: str | None = None,
    ) -> ApiSyncLog:
        """Record a single external API call under a run."""
        log = ApiSyncLog(
            etl_run_id=run.id,
            source=source,
            endpoint=endpoint,
            http_status=http_status,
            status=status,
            duration_ms=duration_ms,
            message=message,
        )
        self._session.add(log)
        self._session.flush()
        return log
