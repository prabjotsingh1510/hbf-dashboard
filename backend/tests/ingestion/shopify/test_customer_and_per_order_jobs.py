"""Tests for customers, and for the entities Shopify only serves per order (refunds, transactions).

The streaming contract itself is proven once against ``ShopifyStreamingJob``; these cover what these
jobs add — the authoritative customer UPSERT, the per-order fan-out, and the foreign-key dependency on
orders already being in the raw layer.

Durability assertions read from a **separate session**. No Shopify call is made.
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.enums import SyncStatus
from app.db.models.raw.shopify_customer import RawShopifyCustomer
from app.db.models.raw.shopify_order import RawShopifyOrder
from app.db.models.raw.shopify_refund import RawShopifyRefund
from app.db.models.raw.shopify_transaction import RawShopifyTransaction
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.customers_job import ShopifyCustomersJob
from app.ingestion.shopify.orders_job import ShopifyOrdersJob
from app.ingestion.shopify.refunds_job import ShopifyRefundsJob
from app.ingestion.shopify.transactions_job import ShopifyTransactionsJob
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from tests.ingestion.shopify.conftest import API_VERSION, order_payload, paged_handler

pytestmark = pytest.mark.usefixtures("pg_engine")

CUSTOMERS_PATH = f"/admin/api/{API_VERSION}/customers.json"


def _config(**kwargs: Any) -> ShopifyConnectorConfig:
    return ShopifyConnectorConfig(source="shopify", **kwargs)


def customer_payload(customer_id: int, **overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "id": customer_id,
        "email": f"c{customer_id}@example.com",
        "phone": "+919000000001",
        "first_name": "Asha",
        "last_name": "R",
        "accepts_marketing": True,
        "orders_count": 3,
        "total_spent": "4500.00",
        "created_at": "2026-01-05T09:00:00+05:30",
        "updated_at": "2026-06-01T09:00:00+05:30",
    }
    payload.update(overrides)
    return payload


def per_order_handler(
    orders: list[list[dict[str, Any]]],
    *,
    children: dict[int, list[dict[str, Any]]],
    child_segment: str,
    child_root_key: str,
) -> Callable[[httpx.Request], httpx.Response]:
    """Serve a paginated order stream plus each order's per-order child endpoint."""
    calls: list[str] = []
    orders_path = f"/admin/api/{API_VERSION}/orders.json"

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        path = request.url.path
        if path.endswith(f"/{child_segment}.json") and "/orders/" in path:
            order_id = int(path.split("/orders/")[1].split("/")[0])
            return httpx.Response(
                200, json={child_root_key: children.get(order_id, [])}, request=request
            )
        page_info = request.url.params.get("page_info")
        index = 0 if page_info is None else int(page_info.split("-")[1]) - 1
        headers = {}
        if index + 1 < len(orders):
            base = str(request.url.copy_with(query=None)).split("?")[0]
            headers["Link"] = f'<{base}?limit=50&page_info=page-{index + 2}>; rel="next"'
        return httpx.Response(200, json={"orders": orders[index]}, headers=headers, request=request)

    handler.calls = calls  # type: ignore[attr-defined]
    assert orders_path  # documents which stream drives the job
    return handler


def _ingest_orders(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
    payloads: list[dict[str, Any]],
) -> None:
    """Orders must exist before their children can be written (NOT NULL FK)."""
    with session_factory() as session:
        ShopifyOrdersJob(
            session, _config(), make_client(paged_handler([payloads])), endpoints
        ).execute()


# --------------------------------------------------------------------------- customers
def test_customers_stream_into_the_raw_layer(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    payload = customer_payload(7890123456)
    handler = paged_handler([[payload]], root_key="customers", path=CUSTOMERS_PATH)
    job = ShopifyCustomersJob(db_session, _config(), make_client(handler), endpoints)

    assert job.execute().status is SyncStatus.SUCCESS
    with session_factory() as session:
        customer = session.execute(select(RawShopifyCustomer)).scalar_one()
        assert customer.shopify_customer_id == 7890123456
        assert customer.email == "c7890123456@example.com"
        assert customer.first_name == "Asha"
        assert customer.accepts_marketing is True
        assert customer.total_spent == Decimal("4500.00")
        assert customer.source_payload == payload


def test_customers_job_fills_in_the_stub_left_by_orders(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Orders insert a stub DO NOTHING; the dedicated job is authoritative and overwrites it."""
    order = order_payload(1)
    customer_id = order["customer"]["id"]
    _ingest_orders(session_factory, make_client, endpoints, [order])

    with session_factory() as session:
        stub = session.execute(select(RawShopifyCustomer)).scalar_one()
        assert stub.email is None, "the order only carried {'id': ...}"

    full = customer_payload(customer_id)
    with session_factory() as session:
        handler = paged_handler([[full]], root_key="customers", path=CUSTOMERS_PATH)
        assert (
            ShopifyCustomersJob(session, _config(), make_client(handler), endpoints).execute().status
            is SyncStatus.SUCCESS
        )

    with session_factory() as session:
        customer = session.execute(select(RawShopifyCustomer)).scalar_one()
        assert customer.email == full["email"]
        assert customer.first_name == "Asha"
        assert session.execute(select(func.count()).select_from(RawShopifyCustomer)).scalar_one() == 1


def test_orders_rerun_cannot_clobber_the_full_customer(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """The DO NOTHING stub path must stay non-destructive even after customers has run."""
    order = order_payload(1)
    customer_id = order["customer"]["id"]
    _ingest_orders(session_factory, make_client, endpoints, [order])
    with session_factory() as session:
        handler = paged_handler(
            [[customer_payload(customer_id)]], root_key="customers", path=CUSTOMERS_PATH
        )
        ShopifyCustomersJob(session, _config(), make_client(handler), endpoints).execute()

    _ingest_orders(session_factory, make_client, endpoints, [order])  # orders runs again

    with session_factory() as session:
        customer = session.execute(select(RawShopifyCustomer)).scalar_one()
        assert customer.email == f"c{customer_id}@example.com", "the stub must not win"
        assert customer.first_name == "Asha"


# --------------------------------------------------------------------------- transactions
def test_transactions_are_fetched_per_order_and_linked(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    orders = [order_payload(4567890123456), order_payload(4567890123457)]
    _ingest_orders(session_factory, make_client, endpoints, orders)

    children = {
        4567890123456: [
            {"id": 800, "kind": "sale", "status": "success", "amount": "1499.00",
             "gateway": "razorpay", "processed_at": "2026-06-01T10:00:05+05:30"}
        ],
        4567890123457: [
            {"id": 900, "kind": "refund", "status": "success", "amount": "799.00",
             "gateway": "razorpay", "processed_at": "2026-06-03T09:00:05+05:30"}
        ],
    }
    handler = per_order_handler(
        [orders], children=children, child_segment="transactions", child_root_key="transactions"
    )
    with session_factory() as session:
        result = ShopifyTransactionsJob(session, _config(), make_client(handler), endpoints).execute()

    assert result.status is SyncStatus.SUCCESS
    with session_factory() as session:
        rows = list(
            session.execute(
                select(RawShopifyTransaction).order_by(RawShopifyTransaction.shopify_transaction_id)
            ).scalars()
        )
        internal = {
            o.shopify_order_id: o.id
            for o in session.execute(select(RawShopifyOrder)).scalars()
        }
        assert [r.shopify_transaction_id for r in rows] == [800, 900]
        assert rows[0].order_id == internal[4567890123456]
        assert rows[1].order_id == internal[4567890123457]
        assert rows[0].kind == "sale"
        assert rows[1].amount == Decimal("799.00")


def test_transactions_skip_orders_missing_from_raw_rather_than_failing(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """A child cannot be written without its order (NOT NULL FK), so it is skipped and counted."""
    orders = [order_payload(999111)]  # never ingested
    handler = per_order_handler(
        [orders],
        children={999111: [{"id": 1, "kind": "sale", "amount": "1.00"}]},
        child_segment="transactions",
        child_root_key="transactions",
    )
    job = ShopifyTransactionsJob(db_session, _config(), make_client(handler), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.SUCCESS, "a missing order is a gap, not a crash"
    assert result.statistics.skipped == 1
    with session_factory() as session:
        assert (
            session.execute(select(func.count()).select_from(RawShopifyTransaction)).scalar_one() == 0
        )


def test_transactions_replay_is_idempotent(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    orders = [order_payload(4567890123456)]
    _ingest_orders(session_factory, make_client, endpoints, orders)
    children = {4567890123456: [{"id": 800, "kind": "sale", "amount": "1499.00"}]}

    for _ in range(2):
        with session_factory() as session:
            handler = per_order_handler(
                [orders], children=children, child_segment="transactions", child_root_key="transactions"
            )
            ShopifyTransactionsJob(
                session, _config(), make_client(handler), endpoints, resume=False
            ).execute()

    with session_factory() as session:
        assert (
            session.execute(select(func.count()).select_from(RawShopifyTransaction)).scalar_one() == 1
        )


# --------------------------------------------------------------------------- refunds
def test_refunds_are_fetched_per_order_and_amounts_summed(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    orders = [order_payload(4567890123457)]
    _ingest_orders(session_factory, make_client, endpoints, orders)

    children = {
        4567890123457: [
            {
                "id": 321000,
                "note": "customer request",
                "processed_at": "2026-06-03T09:00:05+05:30",
                "transactions": [{"id": 900, "amount": "500.00"}, {"id": 901, "amount": "299.00"}],
            }
        ]
    }
    handler = per_order_handler(
        [orders], children=children, child_segment="refunds", child_root_key="refunds"
    )
    with session_factory() as session:
        assert (
            ShopifyRefundsJob(session, _config(), make_client(handler), endpoints).execute().status
            is SyncStatus.SUCCESS
        )

    with session_factory() as session:
        refund = session.execute(select(RawShopifyRefund)).scalar_one()
        assert refund.shopify_refund_id == 321000
        assert refund.reason == "customer request"
        assert refund.amount == Decimal("799.00"), "summed across the refund's transactions"


def test_refunds_from_the_endpoint_agree_with_those_embedded_in_orders(
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Both paths write raw_shopify_refunds; they share a mapper and must not drift apart."""
    refund = {
        "id": 321000,
        "note": "customer request",
        "processed_at": "2026-06-03T09:00:05+05:30",
        "transactions": [{"id": 900, "amount": "799.00"}],
    }
    order = order_payload(4567890123457, refunds=[refund])
    _ingest_orders(session_factory, make_client, endpoints, [order])
    with session_factory() as session:
        from_orders = session.execute(select(RawShopifyRefund)).scalar_one()
        embedded = (from_orders.amount, from_orders.reason, from_orders.source_payload)

    handler = per_order_handler(
        [[order]], children={4567890123457: [refund]}, child_segment="refunds", child_root_key="refunds"
    )
    with session_factory() as session:
        ShopifyRefundsJob(session, _config(), make_client(handler), endpoints, resume=False).execute()

    with session_factory() as session:
        rows = list(session.execute(select(RawShopifyRefund)).scalars())
    assert len(rows) == 1, "same refund id -> UPSERT, never a duplicate"
    assert (rows[0].amount, rows[0].reason, rows[0].source_payload) == embedded


def test_per_order_jobs_use_the_smaller_page_size(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Sub-requests run inside the page transaction, so the order page is deliberately smaller."""
    from app.ingestion.checkpoint import Checkpoint

    job = ShopifyTransactionsJob(
        db_session, _config(page_size=250), make_client(paged_handler([[]])), endpoints
    )
    params = job.initial_params(Checkpoint())
    assert params["limit"] == 50, "per_order_page_size, not page_size"
    assert params["status"] == "any"
