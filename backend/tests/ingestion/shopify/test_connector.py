"""Tests for ShopifyConnector — ordering, selection, aggregation, and failure isolation.

The connector contributes only wiring and order; execution comes from ``BaseConnector.run``. So these
pin the things that *are* its responsibility, above all the execution order, which is a dependency
graph rather than a preference: refunds and transactions carry NOT NULL foreign keys to orders.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.db.enums import SyncStatus
from app.ingestion.results import SyncResult
from app.ingestion.shopify import ENTITIES, ShopifyConnector, ShopifyConnectorConfig
from app.ingestion.shopify.collections_job import ShopifyCollectionsJob
from app.ingestion.shopify.customers_job import ShopifyCustomersJob
from app.ingestion.shopify.inventory_job import ShopifyInventoryJob
from app.ingestion.shopify.orders_job import ShopifyOrdersJob
from app.ingestion.shopify.products_job import ShopifyProductsJob
from app.ingestion.shopify.refunds_job import ShopifyRefundsJob
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.ingestion.shopify.transactions_job import ShopifyTransactionsJob
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from tests.ingestion.shopify.conftest import paged_handler

pytestmark = pytest.mark.usefixtures("pg_engine")

EXPECTED_ORDER = [
    "orders",
    "products",
    "collections",
    "inventory_levels",
    "customers",
    "refunds",
    "transactions",
]


def _connector(
    session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
    **kwargs: Any,
) -> ShopifyConnector:
    return ShopifyConnector(
        session,
        ShopifyConnectorConfig(source="shopify", location_ids=[111]),
        make_client(paged_handler([[]])),
        endpoints,
        **kwargs,
    )


def test_execution_order_is_the_dependency_order(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Orders first: refunds/transactions have NOT NULL FKs to raw_shopify_orders."""
    jobs = _connector(db_session, make_client, endpoints).build_jobs()

    assert [job.entity for job in jobs] == EXPECTED_ORDER
    assert [type(job) for job in jobs] == [
        ShopifyOrdersJob,
        ShopifyProductsJob,
        ShopifyCollectionsJob,
        ShopifyInventoryJob,
        ShopifyCustomersJob,
        ShopifyRefundsJob,
        ShopifyTransactionsJob,
    ]
    orders_at = jobs.index(next(j for j in jobs if j.entity == "orders"))
    for dependent in ("refunds", "transactions", "customers"):
        assert orders_at < jobs.index(next(j for j in jobs if j.entity == dependent))


def test_every_job_is_a_streaming_job_sharing_the_connector_collaborators(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Reuse, not duplication: one metrics collector and one checkpoint store across the run."""
    connector = _connector(db_session, make_client, endpoints)
    jobs = connector.build_jobs()

    assert all(isinstance(job, ShopifyStreamingJob) for job in jobs)
    assert all(job.metrics is connector.metrics for job in jobs)  # type: ignore[attr-defined]
    checkpoint_stores = {id(job.checkpoints) for job in jobs}  # type: ignore[attr-defined]
    assert len(checkpoint_stores) == 1, "one store serves every entity; it is keyed (source, entity)"


def test_entities_can_be_selected_and_are_forced_back_into_order(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    connector = _connector(
        db_session, make_client, endpoints, entities=["transactions", "orders", "products"]
    )
    assert [job.entity for job in connector.build_jobs()] == ["orders", "products", "transactions"]


def test_unknown_entity_is_rejected(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    with pytest.raises(ValueError, match="Unknown Shopify entities: widgets"):
        _connector(db_session, make_client, endpoints, entities=["orders", "widgets"])


def test_entity_list_matches_the_job_order(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    assert list(ENTITIES) == EXPECTED_ORDER
    assert [job.entity for job in _connector(db_session, make_client, endpoints).build_jobs()] == list(
        ENTITIES
    )


def test_resume_and_max_pages_reach_every_job(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    jobs = _connector(db_session, make_client, endpoints, resume=False, max_pages=3).build_jobs()
    assert all(job.resume is False for job in jobs)  # type: ignore[attr-defined]
    assert all(job.max_pages == 3 for job in jobs)  # type: ignore[attr-defined]


def test_one_failing_entity_does_not_abort_the_others(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Each entity keeps its own checkpoint, so a partial run is recoverable rather than lost."""
    connector = _connector(db_session, make_client, endpoints, entities=["orders", "products"])
    executed: list[str] = []

    def fake_execute(self: Any) -> SyncResult:
        executed.append(self.entity)
        status = SyncStatus.FAILED if self.entity == "orders" else SyncStatus.SUCCESS
        return SyncResult(entity=self.entity, status=status)

    monkeypatch.setattr(ShopifyOrdersJob, "execute", fake_execute)
    monkeypatch.setattr(ShopifyProductsJob, "execute", fake_execute)

    summary = connector.run()

    assert executed == ["orders", "products"], "a failure must not stop the remaining entities"
    assert summary.status is SyncStatus.PARTIAL
    assert {r.entity: r.status for r in summary.results} == {
        "orders": SyncStatus.FAILED,
        "products": SyncStatus.SUCCESS,
    }


def test_summary_aggregates_the_source(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connector = _connector(db_session, make_client, endpoints, entities=["orders"])
    monkeypatch.setattr(
        ShopifyOrdersJob,
        "execute",
        lambda self: SyncResult(entity=self.entity, status=SyncStatus.SUCCESS),
    )

    summary = connector.run()

    assert summary.source == "shopify"
    assert connector.name == "Shopify"
    assert summary.status is SyncStatus.SUCCESS
