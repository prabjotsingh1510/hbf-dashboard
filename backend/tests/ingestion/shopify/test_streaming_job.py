"""Tests for ShopifyStreamingJob — the streaming/checkpoint/resume contract.

The behaviour that matters here is what the base job could not give Shopify: pages commit one at a
time, the checkpoint never runs ahead of committed data, and an interrupted stream resumes instead of
restarting. Each assertion is made from a *separate* session where durability is the point, so a
passing test means the data really committed rather than merely sitting in the job's identity map.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.enums import SyncStatus
from app.db.models.raw.shopify_order import RawShopifyOrder
from app.db.models.system.etl_run import EtlRun
from app.db.models.system.source_sync_state import SourceSyncState
from app.exceptions import ConnectorException
from app.ingestion.checkpoint import Checkpoint, CheckpointStore
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from app.repositories.generic import GenericRepository
from app.repositories.upsert import UpsertSpec
from tests.ingestion.shopify.conftest import order_payload, page_url, paged_handler

pytestmark = pytest.mark.usefixtures("pg_engine")


class _RecordingOrdersJob(ShopifyStreamingJob[Any]):
    """A minimal streaming job: upserts order ids only, and records what each page saw."""

    entity = "orders"

    def __init__(self, *args: Any, explode_on_page: int | None = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.pages_seen: list[int] = []
        self._explode_on_page = explode_on_page

    @property
    def root_key(self) -> str:
        return "orders"

    def endpoint_path(self) -> str:
        return self.endpoints.orders

    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": 250}
        if checkpoint.watermark is not None:
            params["updated_at_min"] = checkpoint.watermark.isoformat()
        return params

    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        self.pages_seen.append(len(records))
        if self._explode_on_page is not None and len(self.pages_seen) == self._explode_on_page:
            raise ConnectorException("process_page blew up")
        rows = [
            {"shopify_order_id": record["id"], "currency": record["currency"]}
            for record in records
        ]
        repo = GenericRepository(self.session, RawShopifyOrder)
        statistics.add_inserted(
            repo.bulk_upsert(rows, UpsertSpec(conflict_columns=("shopify_order_id",)))
        )


def _make_job(
    session: Session,
    client: ShopifyClient,
    endpoints: ShopifyEndpoints,
    **kwargs: Any,
) -> _RecordingOrdersJob:
    return _RecordingOrdersJob(
        session, ShopifyConnectorConfig(source="shopify"), client, endpoints, **kwargs
    )


def _committed_order_ids(factory: sessionmaker[Session]) -> list[int]:
    """Read order ids from a fresh session — proves the rows are actually committed."""
    with factory() as session:
        return list(
            session.execute(
                select(RawShopifyOrder.shopify_order_id).order_by(RawShopifyOrder.shopify_order_id)
            ).scalars()
        )


def _sync_state(factory: sessionmaker[Session]) -> SourceSyncState | None:
    with factory() as session:
        return session.execute(select(SourceSyncState)).scalar_one_or_none()


def test_streams_every_page_and_persists_all_records(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1), order_payload(2)], [order_payload(3)], [order_payload(4)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.SUCCESS
    assert job.pages_seen == [2, 1, 1]
    assert result.statistics.records_processed == 4
    assert _committed_order_ids(session_factory) == [1, 2, 3, 4]


def test_each_page_commits_independently_of_later_failure(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """The reason this class exists: page 3 failing must not undo pages 1 and 2."""
    pages = [[order_payload(1)], [order_payload(2)], [order_payload(3)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints, explode_on_page=3)

    result = job.execute()

    assert result.status is SyncStatus.FAILED
    assert "process_page blew up" in (result.error_message or "")
    # Pages 1-2 survived; page 3 rolled back.
    assert _committed_order_ids(session_factory) == [1, 2]


def test_failure_retains_checkpoint_pointing_at_the_uncommitted_page(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)], [order_payload(3)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints, explode_on_page=3)

    job.execute()

    state = _sync_state(session_factory)
    assert state is not None
    # Page 2 committed, so the stored cursor is page 3's url — the first page NOT persisted.
    assert state.cursor == page_url("page-3")
    assert state.pages_completed == 2
    assert state.is_resumable


def test_checkpoint_never_advances_past_committed_data(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Checkpoint and page data share one transaction, so they can't disagree."""
    pages = [[order_payload(1)], [order_payload(2)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints, explode_on_page=1)

    job.execute()

    # The very first page failed: no data, and therefore no checkpoint row at all.
    assert _committed_order_ids(session_factory) == []
    assert _sync_state(session_factory) is None


def test_resume_continues_from_the_stored_cursor(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)], [order_payload(3)]]

    failing = _make_job(
        db_session, make_client(paged_handler(pages, fail_on=3)), endpoints
    )
    assert failing.execute().status is SyncStatus.FAILED
    assert _committed_order_ids(session_factory) == [1, 2]

    # A fresh run picks up where the last one stopped.
    handler = paged_handler(pages)
    with session_factory() as resume_session:
        resumed = _make_job(resume_session, make_client(handler), endpoints)
        result = resumed.execute()

    assert result.status is SyncStatus.SUCCESS
    assert resumed.pages_seen == [1], "resume must fetch only the outstanding page, not restart"
    assert handler.calls[0] == page_url("page-3")  # type: ignore[attr-defined]
    assert _committed_order_ids(session_factory) == [1, 2, 3]


def test_successful_run_clears_the_cursor_and_sets_the_watermark(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints)

    job.execute()

    state = _sync_state(session_factory)
    assert state is not None
    assert state.cursor is None, "a completed sync must not look resumable"
    assert not state.is_resumable
    assert state.last_success_at is not None


def test_resume_disabled_restarts_the_stream(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)], [order_payload(3)]]
    _make_job(db_session, make_client(paged_handler(pages, fail_on=3)), endpoints).execute()

    handler = paged_handler(pages)
    with session_factory() as fresh:
        job = _make_job(fresh, make_client(handler), endpoints, resume=False)
        job.execute()

    assert job.pages_seen == [1, 1, 1], "resume=False must replay the whole stream"
    assert handler.calls[0].endswith("page_info=page-3") is False  # type: ignore[attr-defined]


def test_replaying_a_page_is_idempotent(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Resume re-reads the interrupted page, so UPSERT-by-external-id must converge (ADR-003)."""
    pages = [[order_payload(1), order_payload(2)]]
    for _ in range(2):
        with session_factory() as session:
            _make_job(session, make_client(paged_handler(pages)), endpoints, resume=False).execute()

    with session_factory() as session:
        total = session.execute(select(func.count()).select_from(RawShopifyOrder)).scalar_one()
    assert total == 2


def test_run_history_records_success(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1), order_payload(2)]]
    result = _make_job(db_session, make_client(paged_handler(pages)), endpoints).execute()

    with session_factory() as session:
        run = session.get(EtlRun, result.etl_run_id)
        assert run is not None
        assert run.status is SyncStatus.SUCCESS
        assert run.source == "shopify"
        assert run.run_type == "orders"
        assert run.rows_read == 2


def test_run_history_records_failure(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints, explode_on_page=2)

    result = job.execute()

    with session_factory() as session:
        run = session.get(EtlRun, result.etl_run_id)
        assert run is not None
        assert run.status is SyncStatus.FAILED
        assert "process_page blew up" in (run.error_message or "")


def test_http_failure_mid_stream_is_captured_not_raised(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)]]
    job = _make_job(db_session, make_client(paged_handler(pages, fail_on=2)), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.FAILED
    assert _committed_order_ids(session_factory) == [1]
    assert (_sync_state(session_factory) or SourceSyncState()).cursor == page_url("page-2")


def test_metrics_aggregate_pages_records_and_http_calls(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1), order_payload(2)], [order_payload(3)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints)

    job.execute()

    assert job.metrics.records_downloaded == 3
    assert job.metrics.api_calls == 2, "one HTTP GET per page, folded in from the SDK client"
    # The job counts pages itself and also merges the client's metrics; if ShopifyCursorPaginator
    # ever starts calling client.metrics.record_page(), pages would silently double-count.
    assert job.metrics.pages == 2
    assert job.metrics.errors == 0
    assert job.metrics.duration_seconds is not None


def test_metrics_record_the_error_on_failure(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints, explode_on_page=2)

    job.execute()

    assert job.metrics.errors >= 1


def test_max_pages_stops_early_and_stays_resumable(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[order_payload(1)], [order_payload(2)], [order_payload(3)]]
    job = _make_job(db_session, make_client(paged_handler(pages)), endpoints, max_pages=2)

    result = job.execute()

    assert result.status is SyncStatus.SUCCESS
    assert job.pages_seen == [1, 1]
    assert _committed_order_ids(session_factory) == [1, 2]


def test_non_advancing_cursor_is_caught_rather_than_looping_forever(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """The SDK paginator's guard must still apply — a repeated next link is a bug, not a stream."""

    def handler(request: object) -> Any:
        import httpx

        assert isinstance(request, httpx.Request)
        return httpx.Response(
            200,
            json={"orders": [order_payload(1)]},
            headers={"Link": f'<{page_url("stuck")}>; rel="next"'},
            request=request,
        )

    job = _make_job(db_session, make_client(handler), endpoints)
    result = job.execute()

    assert result.status is SyncStatus.FAILED
    assert "did not advance" in (result.error_message or "")


def test_empty_first_page_completes_cleanly(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    job = _make_job(db_session, make_client(paged_handler([[]])), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.SUCCESS
    assert result.statistics.records_processed == 0
    assert _committed_order_ids(session_factory) == []


def test_base_materializing_contract_is_disabled(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    job = _make_job(db_session, make_client(paged_handler([[]])), endpoints)

    with pytest.raises(NotImplementedError, match="process_page"):
        job.fetch()
    with pytest.raises(NotImplementedError, match="process_page"):
        job.persist([], SyncStatistics())


def test_hook_reading_the_database_does_not_break_per_page_durability(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """A subclass hook querying the DB must not leave a transaction open across the loop.

    If one were left open, TransactionManager.begin() would quietly use a SAVEPOINT and the per-page
    commits would stop being durable — the exact failure this class exists to prevent.
    """

    class _QueryingJob(_RecordingOrdersJob):
        def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
            # A perfectly reasonable thing for a subclass to do; it opens a transaction.
            self.session.execute(select(func.count()).select_from(RawShopifyOrder)).scalar_one()
            return super().initial_params(checkpoint)

    pages = [[order_payload(1)], [order_payload(2)], [order_payload(3)]]
    job = _QueryingJob(
        db_session,
        ShopifyConnectorConfig(source="shopify"),
        make_client(paged_handler(pages)),
        endpoints,
        explode_on_page=3,
    )

    assert job.execute().status is SyncStatus.FAILED
    assert _committed_order_ids(session_factory) == [1, 2]


def test_a_failing_setup_hook_is_captured_not_raised(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """A hook that fails must produce a FAILED result, not an exception past execute().

    Regression: ``endpoint_path``/``initial_params`` were called before the try-block, so a hook that
    failed for an ordinary reason (e.g. resolving a required Shopify filter over the network) escaped
    ``execute()`` and left its already-committed etl_runs row stuck at RUNNING forever.
    """

    class _FailingSetupJob(_RecordingOrdersJob):
        def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
            raise ConnectorException("cannot resolve required filter")

    job = _FailingSetupJob(
        db_session,
        ShopifyConnectorConfig(source="shopify"),
        make_client(paged_handler([[order_payload(1)]])),
        endpoints,
    )

    result = job.execute()  # must not raise

    assert result.status is SyncStatus.FAILED
    assert "cannot resolve required filter" in (result.error_message or "")
    with session_factory() as session:
        run = session.get(EtlRun, result.etl_run_id)
        assert run is not None
        assert run.status is SyncStatus.FAILED, "the run must not be abandoned at RUNNING"


def test_checkpoint_store_round_trips(db_session: Session) -> None:
    store = CheckpointStore(db_session)
    assert store.load("shopify", "products") == Checkpoint()

    store.save("shopify", "products", cursor="c1", pages_completed=1, records_completed=10)
    db_session.commit()
    assert store.load("shopify", "products").cursor == "c1"

    store.complete("shopify", "products")
    db_session.commit()
    loaded = store.load("shopify", "products")
    assert loaded.cursor is None
    assert not loaded.is_resumable
