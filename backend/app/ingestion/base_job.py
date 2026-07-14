"""Base ingestion job — the reusable per-entity sync skeleton.

A job syncs one entity (e.g. Shopify "orders"). Subclasses implement only ``fetch`` (pull DTOs from
an API — a later milestone) and ``persist`` (map + upsert via a repository). :meth:`execute` wires in
the transaction boundary and sync-history recording so every connector gets durable run history and
atomic data writes for free.

No API calls are made in this milestone; this is the abstraction future connectors build on.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Generic, TypeVar

from loguru import logger
from sqlalchemy.orm import Session

from app.db.enums import SyncStatus
from app.dto.base import BaseDTO
from app.ingestion.config import ConnectorConfig
from app.ingestion.results import SyncResult, SyncStatistics
from app.ingestion.sync_history import SyncHistoryRecorder
from app.transactions.manager import TransactionManager

DTOT = TypeVar("DTOT", bound=BaseDTO)


class BaseIngestionJob(ABC, Generic[DTOT]):
    """Template for syncing one entity end-to-end with history + transactions handled centrally."""

    #: Entity name recorded on the ETL run (e.g. "orders", "campaigns").
    entity: str

    def __init__(
        self,
        session: Session,
        config: ConnectorConfig,
        *,
        recorder: SyncHistoryRecorder | None = None,
    ) -> None:
        self.session = session
        self.config = config
        self.recorder = recorder or SyncHistoryRecorder(session)
        if getattr(self, "entity", None) is None:
            raise ValueError(f"{type(self).__name__} must define 'entity'.")

    @abstractmethod
    def fetch(self) -> Iterable[DTOT]:
        """Fetch DTOs from the source (implemented by a connector in a later milestone)."""

    @abstractmethod
    def persist(self, dtos: Sequence[DTOT], statistics: SyncStatistics) -> None:
        """Map DTOs and write them via a repository, updating ``statistics``."""

    def execute(self) -> SyncResult:
        """Run the job: record start, fetch -> persist inside a transaction, record the outcome.

        The RUNNING marker and the final status are committed independently of the data transaction,
        so a failed data write still leaves an accurate FAILED history row. Returns a
        :class:`SyncResult` (failures are captured, not raised) so a connector can aggregate them.
        """
        run = self.recorder.start_run(self.config.source, self.entity)
        self.session.commit()  # persist the RUNNING marker regardless of what happens next

        statistics = SyncStatistics()
        started_at = datetime.now(UTC)
        try:
            transaction = TransactionManager(self.session)
            with transaction.begin():
                dtos = list(self.fetch())
                statistics.add_processed(len(dtos))
                self.persist(dtos, statistics)
            self.recorder.complete_run(run, statistics, status=SyncStatus.SUCCESS)
            self.session.commit()
            return SyncResult(
                entity=self.entity,
                status=SyncStatus.SUCCESS,
                statistics=statistics,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                etl_run_id=run.id,
            )
        except Exception as exc:  # noqa: BLE001 - capture into SyncResult + history, don't crash the run
            self.session.rollback()
            statistics.add_errors()
            self.recorder.fail_run(run, exc)
            self.session.commit()
            logger.opt(exception=exc).error(
                "Ingestion job '{}' for source '{}' failed.", self.entity, self.config.source
            )
            return SyncResult(
                entity=self.entity,
                status=SyncStatus.FAILED,
                statistics=statistics,
                started_at=started_at,
                finished_at=datetime.now(UTC),
                error_message=str(exc),
                etl_run_id=run.id,
            )
