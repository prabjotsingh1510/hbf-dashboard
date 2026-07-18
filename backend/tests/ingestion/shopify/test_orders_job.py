"""Tests for ShopifyOrdersJob — the order payload's fan-out into the raw layer.

One Shopify order touches five raw tables, so these pin the parts that are easy to get quietly wrong:
child rows linking to the right internal order, a partial embedded customer not destroying a full
one, and the whole page being atomic.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.enums import SyncStatus
from app.db.models.raw.shopify_customer import RawShopifyCustomer
from app.db.models.raw.shopify_line_item import RawShopifyLineItem
from app.db.models.raw.shopify_order import RawShopifyOrder
from app.db.models.raw.shopify_refund import RawShopifyRefund
from app.db.models.system.source_sync_state import SourceSyncState
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.orders_job import ShopifyOrdersJob
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from tests.ingestion.shopify.conftest import order_payload, paged_handler

pytestmark = pytest.mark.usefixtures("pg_engine")


def _make_job(
    session: Session,
    client: ShopifyClient,
    endpoints: ShopifyEndpoints,
    **config_kwargs: Any,
) -> ShopifyOrdersJob:
    return ShopifyOrdersJob(
        session, ShopifyConnectorConfig(**config_kwargs), client, endpoints
    )


def test_order_page_fans_out_into_every_raw_table(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    payload = order_payload(4567890123456)
    payload["refunds"] = [
        {
            "id": 321000,
            "note": "customer request",
            "processed_at": "2026-06-03T09:00:05+05:30",
            "transactions": [{"id": 900, "amount": "799.00"}],
        }
    ]
    job = _make_job(db_session, make_client(paged_handler([[payload]])), endpoints)

    result = job.execute()
    assert result.status is SyncStatus.SUCCESS

    with session_factory() as session:
        order = session.execute(select(RawShopifyOrder)).scalar_one()
        assert order.shopify_order_id == 4567890123456
        assert order.order_number == "3456"  # Shopify sends this as an int
        assert order.total_price == Decimal("1499.00")
        assert order.total_shipping == Decimal("0.00")  # nested inside a price set
        assert order.source_payload == payload  # verbatim (ADR-003)

        line_item = session.execute(select(RawShopifyLineItem)).scalar_one()
        assert line_item.order_id == order.id, "child must link to the internal surrogate key"
        assert line_item.sku == "SKU-1"

        refund = session.execute(select(RawShopifyRefund)).scalar_one()
        assert refund.order_id == order.id
        assert refund.amount == Decimal("799.00")  # summed from the refund's transactions
        assert refund.reason == "customer request"

        customer = session.execute(select(RawShopifyCustomer)).scalar_one()
        assert customer.shopify_customer_id == payload["customer"]["id"]


def test_child_rows_link_to_their_own_order(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """With several orders in one page, every line item must land under the right order."""
    page = [order_payload(11), order_payload(22), order_payload(33)]
    _make_job(db_session, make_client(paged_handler([page])), endpoints).execute()

    with session_factory() as session:
        internal = {
            row.shopify_order_id: row.id
            for row in session.execute(select(RawShopifyOrder)).scalars()
        }
        for line_item in session.execute(select(RawShopifyLineItem)).scalars():
            # order_payload() derives the line item id as order_id * 10.
            expected_external = line_item.shopify_line_item_id // 10
            assert line_item.order_id == internal[expected_external]


def test_embedded_customer_stub_does_not_clobber_a_full_record(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """An order embeds only `{"id": ...}`; that must not null out a fully-synced customer."""
    payload = order_payload(1)
    customer_id = payload["customer"]["id"]
    with session_factory() as seed:
        seed.add(
            RawShopifyCustomer(
                shopify_customer_id=customer_id,
                email="real@example.com",
                first_name="Asha",
                total_spent=Decimal("4500.00"),
                source_payload={"id": customer_id, "email": "real@example.com"},
            )
        )
        seed.commit()

    _make_job(db_session, make_client(paged_handler([[payload]])), endpoints).execute()

    with session_factory() as session:
        customer = session.execute(select(RawShopifyCustomer)).scalar_one()
        assert customer.email == "real@example.com"
        assert customer.first_name == "Asha"
        assert customer.total_spent == Decimal("4500.00")
        assert customer.source_payload == {"id": customer_id, "email": "real@example.com"}


def test_repeated_customer_across_orders_in_one_page(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Two orders from the same customer must not collide inside one INSERT statement."""
    shared = {"id": 7890000042}
    page = [order_payload(1, customer=shared), order_payload(2, customer=shared)]

    result = _make_job(db_session, make_client(paged_handler([page])), endpoints).execute()

    assert result.status is SyncStatus.SUCCESS
    with session_factory() as session:
        customers = list(session.execute(select(RawShopifyCustomer)).scalars())
        assert len(customers) == 1


def test_rerunning_a_page_updates_rather_than_duplicates(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    first = order_payload(7, financial_status="pending")
    _make_job(db_session, make_client(paged_handler([[first]])), endpoints).execute()

    updated = order_payload(7, financial_status="paid")
    with session_factory() as session:
        _make_job(session, make_client(paged_handler([[updated]])), endpoints).execute()

    with session_factory() as session:
        order = session.execute(select(RawShopifyOrder)).scalar_one()
        assert order.financial_status == "paid"
        line_items = list(session.execute(select(RawShopifyLineItem)).scalars())
        assert len(line_items) == 1, "re-ingesting must UPSERT children, not duplicate them"


def test_watermark_advances_to_the_newest_updated_at(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    page = [
        order_payload(1, updated_at="2026-06-01T10:00:00+00:00"),
        order_payload(2, updated_at="2026-06-05T18:30:00+00:00"),
    ]
    _make_job(db_session, make_client(paged_handler([page])), endpoints).execute()

    with session_factory() as session:
        state = session.execute(select(SourceSyncState)).scalar_one()
    assert state.watermark == datetime(2026, 6, 5, 18, 30, tzinfo=UTC)


def test_initial_params_prefer_the_stored_watermark_over_configured_floor(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    job = _make_job(
        db_session,
        make_client(paged_handler([[]])),
        endpoints,
        updated_at_min=datetime(2020, 1, 1, tzinfo=UTC),
        page_size=100,
    )
    watermark = datetime(2026, 6, 5, tzinfo=UTC)

    params = job.initial_params(Checkpoint(watermark=watermark))

    assert params["updated_at_min"] == watermark.isoformat()
    assert params["limit"] == 100
    assert params["status"] == "any"


def test_initial_params_fall_back_to_the_configured_floor(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    floor = datetime(2026, 1, 1, tzinfo=UTC)
    job = _make_job(
        db_session, make_client(paged_handler([[]])), endpoints, updated_at_min=floor
    )

    assert job.initial_params(Checkpoint())["updated_at_min"] == floor.isoformat()


def test_endpoint_comes_from_the_registry(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    job = _make_job(db_session, make_client(paged_handler([[]])), endpoints)

    assert job.endpoint_path() == endpoints.orders
    assert job.endpoint_path() == "/admin/api/2024-01/orders.json"
