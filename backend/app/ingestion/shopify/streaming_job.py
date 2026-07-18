"""Streaming ingestion job for Shopify's cursor-paginated Admin API.

An **additive** extension of :class:`~app.ingestion.base_job.BaseIngestionJob`, not a modification of
it. The base job materializes the whole ``fetch()`` iterator and wraps one transaction around the
entire persist — correct for batch sources (a CSV upload, a day of Meta insights), but unsuitable for
Shopify, where a backfill is an unbounded stream of cursor-paginated pages: the full result set may
not fit comfortably in memory, and a failure on the last page would roll back every page before it.

This class keeps the base's guarantees (durable run history, atomic writes, failures captured into a
:class:`~app.ingestion.results.SyncResult` rather than raised) and changes only the *granularity*:

* **Streaming execution** — pages are processed as they arrive; no full-result list is ever built.
* **Per-page transactions** — each page commits on its own, so completed pages survive a later failure.
* **Checkpoint persistence** — the next-page cursor is written in the *same* transaction as the page's
  data, so the resume point can never drift ahead of what was actually committed.
* **Resume support** — a run picks up from the stored cursor instead of restarting the stream.
* **Metrics aggregation** — per-run page/record counts, folded together with the SDK client's HTTP
  metrics.

Subclasses implement :meth:`process_page` (plus the endpoint hooks) and inherit all of the above;
see :class:`~app.ingestion.shopify.orders_job.ShopifyOrdersJob`.

Re-running a page is safe because the raw layer is UPSERT-by-external-id (ADR-003), so a resume that
replays the interrupted page converges to the same rows.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any, Generic, NoReturn, TypeVar

from loguru import logger
from sqlalchemy.orm import Session

from app.db.enums import SyncStatus
from app.dto.base import BaseDTO
from app.ingestion.base_job import BaseIngestionJob
from app.ingestion.checkpoint import Checkpoint, CheckpointStore
from app.ingestion.config import ConnectorConfig
from app.ingestion.results import SyncResult, SyncStatistics
from app.ingestion.sync_history import SyncHistoryRecorder
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from app.integrations.shopify.metrics import ShopifyMetrics
from app.integrations.shopify.paginator import ShopifyCursorPaginator, parse_next_link
from app.transactions.manager import TransactionManager

DTOT = TypeVar("DTOT", bound=BaseDTO)


class ShopifyStreamingJob(BaseIngestionJob[DTOT], Generic[DTOT]):
    """Template for streaming one cursor-paginated Shopify resource into the raw layer."""

    def __init__(
        self,
        session: Session,
        config: ConnectorConfig,
        client: ShopifyClient,
        endpoints: ShopifyEndpoints,
        *,
        recorder: SyncHistoryRecorder | None = None,
        checkpoints: CheckpointStore | None = None,
        metrics: ShopifyMetrics | None = None,
        max_pages: int | None = None,
        resume: bool = True,
    ) -> None:
        super().__init__(session, config, recorder=recorder)
        self.client = client
        #: The versioned path registry — no Shopify URL is built anywhere else.
        self.endpoints = endpoints
        self.checkpoints = checkpoints or CheckpointStore(session)
        self.metrics = metrics or ShopifyMetrics()
        self.max_pages = max_pages
        #: Set False to ignore a stored cursor and restart the stream from the beginning.
        self.resume = resume

    # ------------------------------------------------------------------ subclass hooks
    @property
    @abstractmethod
    def root_key(self) -> str:
        """The Shopify response envelope key holding this resource's records (e.g. ``"orders"``)."""

    @abstractmethod
    def endpoint_path(self) -> str:
        """The Admin API path for the first page (e.g. ``"orders.json"``)."""

    @abstractmethod
    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        """Query parameters for the first page.

        Receives the stored checkpoint so an incremental run can scope itself to
        ``checkpoint.watermark``. Not called when resuming — Shopify's ``page_info`` cursor already
        encodes the original filters and rejects them being re-sent.
        """

    @abstractmethod
    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        """Map and upsert one page's records, updating ``statistics``.

        Runs inside an open transaction that also carries the page's checkpoint write; raising rolls
        back both. Implementations map DTOs and call repositories — they never commit.
        """

    def extract_watermark(self, records: Sequence[Any]) -> datetime | None:
        """Optional hook: the newest source timestamp on this page, for incremental scoping.

        The default returns ``None`` (every run is a full pull). Override to advance the watermark.
        """
        return None

    # ------------------------------------------------------------------ disabled base contract
    def fetch(self) -> Iterable[DTOT]:
        """Not used: the base's materialize-everything contract is what this class exists to replace."""
        raise NotImplementedError(
            f"{type(self).__name__} streams pages; implement process_page() instead of fetch()."
        )

    def persist(self, dtos: Sequence[DTOT], statistics: SyncStatistics) -> NoReturn:
        """Not used: persistence happens per page inside :meth:`process_page`."""
        raise NotImplementedError(
            f"{type(self).__name__} persists per page; implement process_page() instead of persist()."
        )

    # ------------------------------------------------------------------ execution
    def execute(self) -> SyncResult:
        """Stream every page into the raw layer, committing and checkpointing one page at a time."""
        checkpoint = self.checkpoints.load(self.config.source, self.entity)
        run = self.recorder.start_run(self.config.source, self.entity)
        self.session.commit()  # persist the RUNNING marker regardless of what happens next

        statistics = SyncStatistics()
        started_at = datetime.now(UTC)
        self.metrics.start()

        resume_cursor = checkpoint.cursor if self.resume else None
        pages_done = checkpoint.pages_completed if resume_cursor else 0
        records_done = checkpoint.records_completed if resume_cursor else 0
        watermark = checkpoint.watermark
        transaction = TransactionManager(self.session)

        try:
            if resume_cursor:
                logger.info(
                    "Resuming Shopify '{}' sync from checkpoint after {} page(s).",
                    self.entity,
                    pages_done,
                )
            # Inside the try: these hooks reach the network (resolving a Shopify filter can need its
            # own request), so they can fail for ordinary reasons and must be captured into a FAILED
            # SyncResult like any other failure — never raised past a run whose RUNNING marker is
            # already committed.
            start_url = resume_cursor or self.endpoint_path()
            params = None if resume_cursor else self.initial_params(checkpoint)

            # The loop depends on the session having no transaction open: TransactionManager.begin()
            # silently degrades to a SAVEPOINT when one is already active, which would leave every
            # "page commit" nested inside an outer transaction and undo the durability this class
            # exists for. Draining here means a hook that read the database cannot break that.
            if self.session.in_transaction():
                self.session.commit()

            paginator = ShopifyCursorPaginator(self.client, max_pages=self.max_pages)

            for response in paginator.pages(start_url, params=params):
                # Read the resume point from the page we are about to commit, so the stored cursor
                # always points at the first page NOT yet persisted.
                next_cursor = parse_next_link(response.headers.get("Link"))
                records = self.client.validate(response, root_key=self.root_key)

                with transaction.begin():
                    statistics.add_processed(len(records))
                    self.process_page(records, statistics)
                    pages_done += 1
                    records_done += len(records)
                    self.checkpoints.save(
                        self.config.source,
                        self.entity,
                        cursor=next_cursor,
                        pages_completed=pages_done,
                        records_completed=records_done,
                        etl_run_id=run.id,
                    )

                self.metrics.record_page()
                self.metrics.record_records(len(records))
                watermark = _newest(watermark, self.extract_watermark(records))
                logger.debug(
                    "Shopify '{}' page {} committed ({} record(s)).",
                    self.entity,
                    pages_done,
                    len(records),
                )

            with transaction.begin():
                self.checkpoints.complete(
                    self.config.source, self.entity, watermark=watermark, etl_run_id=run.id
                )

            self.recorder.complete_run(run, statistics, status=SyncStatus.SUCCESS)
            self.session.commit()
            return self._result(run, statistics, started_at, SyncStatus.SUCCESS)

        except Exception as exc:  # noqa: BLE001 - captured into SyncResult + history, as the base does
            # Rolls back only the page in flight; pages already committed keep their checkpoint, which
            # is what the next run resumes from.
            self.session.rollback()
            statistics.add_errors()
            self.metrics.record_error()
            self.recorder.fail_run(run, exc)
            self.session.commit()
            logger.opt(exception=exc).error(
                "Shopify '{}' sync failed after {} committed page(s); checkpoint retained for resume.",
                self.entity,
                pages_done,
            )
            return self._result(run, statistics, started_at, SyncStatus.FAILED, error=str(exc))

        finally:
            self.metrics.finish()
            self.metrics.merge_request_metrics(self.client.metrics)

    def _result(
        self,
        run: Any,
        statistics: SyncStatistics,
        started_at: datetime,
        status: SyncStatus,
        *,
        error: str | None = None,
    ) -> SyncResult:
        return SyncResult(
            entity=self.entity,
            status=status,
            statistics=statistics,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            error_message=error,
            etl_run_id=run.id,
        )


def _newest(current: datetime | None, candidate: datetime | None) -> datetime | None:
    """Return the later of two optional timestamps."""
    if candidate is None:
        return current
    if current is None:
        return candidate
    return max(current, candidate)


__all__ = ["ShopifyStreamingJob"]
