"""Fixtures for Shopify ingestion-job tests.

The ``pg_engine`` fixture (real schema on a throwaway PostgreSQL database) is shared — see
``tests/ingestion/conftest.py``. No Shopify call is ever made: pages are served by an
``httpx.MockTransport``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import httpx
import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.constants import SCHEMA_RAW, SCHEMA_SYSTEM
from app.db.session import create_session_factory
from app.integrations.base.client import BaseHTTPClient
from app.integrations.shopify import ShopifyClient, ShopifyConfig
from app.integrations.shopify.auth import ShopifyTokenAuth
from app.integrations.shopify.endpoints import ShopifyEndpoints

Handler = Callable[[httpx.Request], httpx.Response]

STORE = "my-store"
API_VERSION = "2024-01"
BASE_URL = f"https://{STORE}.myshopify.com"
ORDERS_PATH = f"/admin/api/{API_VERSION}/orders.json"

#: Tables these tests write; emptied between tests for isolation.
_TABLES = (
    f"{SCHEMA_RAW}.raw_shopify_line_items",
    f"{SCHEMA_RAW}.raw_shopify_refunds",
    f"{SCHEMA_RAW}.raw_shopify_transactions",
    f"{SCHEMA_RAW}.raw_shopify_orders",
    f"{SCHEMA_RAW}.raw_shopify_customers",
    f"{SCHEMA_RAW}.raw_shopify_products",
    f"{SCHEMA_RAW}.raw_shopify_collections",
    f"{SCHEMA_RAW}.raw_shopify_inventory_levels",
    f"{SCHEMA_SYSTEM}.api_sync_logs",
    f"{SCHEMA_SYSTEM}.etl_runs",
    f"{SCHEMA_SYSTEM}.source_sync_state",
)


@pytest.fixture()
def session_factory(pg_engine: Engine) -> Iterator[sessionmaker[Session]]:
    """Production-shaped session factory; truncates the touched tables after each test."""
    factory = create_session_factory(pg_engine)
    try:
        yield factory
    finally:
        with pg_engine.begin() as connection:
            connection.execute(text(f"TRUNCATE {', '.join(_TABLES)} RESTART IDENTITY CASCADE"))


@pytest.fixture()
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """A session for the job under test."""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def endpoints() -> ShopifyEndpoints:
    return ShopifyEndpoints(API_VERSION)


@pytest.fixture()
def make_client() -> Callable[[Handler], ShopifyClient]:
    """Builds a ShopifyClient backed by a mock transport, with sleeping disabled."""

    def _make(handler: Handler) -> ShopifyClient:
        config = ShopifyConfig(
            _env_file=None, store=STORE, api_version=API_VERSION, access_token="shpat_test"
        )
        base = BaseHTTPClient(
            config.to_integration_config(),
            auth=ShopifyTokenAuth(config.access_token),
            transport=httpx.MockTransport(handler),
            sleep=lambda _seconds: None,
        )
        return ShopifyClient(config, http_client=base)

    return _make


def order_payload(order_id: int, **overrides: Any) -> dict[str, Any]:
    """A minimal but realistic Shopify order payload."""
    payload: dict[str, Any] = {
        "id": order_id,
        "order_number": order_id % 10000,
        "email": f"customer{order_id}@example.com",
        "financial_status": "paid",
        "fulfillment_status": "fulfilled",
        "cancel_reason": None,
        "currency": "INR",
        "total_price": "1499.00",
        "subtotal_price": "1299.00",
        "total_discounts": "0.00",
        "total_tax": "200.00",
        "total_shipping_price_set": {"shop_money": {"amount": "0.00", "currency_code": "INR"}},
        "tags": "vip",
        "processed_at": "2026-06-01T10:00:00+05:30",
        "created_at": "2026-06-01T10:00:00+05:30",
        "updated_at": "2026-06-01T10:05:00+05:30",
        "customer": {"id": 7890000000 + (order_id % 100)},
        "line_items": [
            {
                "id": order_id * 10,
                "product_id": 555,
                "variant_id": 999,
                "title": "Widget",
                "sku": "SKU-1",
                "quantity": 2,
                "price": "649.50",
                "total_discount": "0.00",
            }
        ],
    }
    payload.update(overrides)
    return payload


def page_url(page_info: str, *, path: str = ORDERS_PATH) -> str:
    """The absolute next-page URL Shopify would hand back."""
    return f"{BASE_URL}{path}?limit=250&page_info={page_info}"


def paged_handler(
    pages: list[list[dict[str, Any]]],
    *,
    fail_on: int | None = None,
    root_key: str = "orders",
    path: str = ORDERS_PATH,
    locations: list[dict[str, Any]] | None = None,
) -> Handler:
    """Serve ``pages`` in order, linking each to the next; optionally 500 on a given page (1-based).

    Routing is by ``page_info``: the first request has none, page N carries ``page-N``. ``locations``
    additionally serves ``/locations.json`` — the lookup the inventory job makes before it can query
    ``inventory_levels`` at all.
    """
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path.endswith("/locations.json"):
            return httpx.Response(200, json={"locations": locations or []}, request=request)
        page_info = request.url.params.get("page_info")
        index = 0 if page_info is None else int(page_info.split("-")[1]) - 1
        if fail_on is not None and index + 1 == fail_on:
            return httpx.Response(500, json={"errors": "boom"}, request=request)
        headers = {}
        if index + 1 < len(pages):
            headers["Link"] = f'<{page_url(f"page-{index + 2}", path=path)}>; rel="next"'
        return httpx.Response(200, json={root_key: pages[index]}, headers=headers, request=request)

    handler.calls = calls  # type: ignore[attr-defined]
    return handler


def product_payload(product_id: int, **overrides: Any) -> dict[str, Any]:
    """A minimal but realistic Shopify product payload."""
    payload: dict[str, Any] = {
        "id": product_id,
        "title": f"Product {product_id}",
        "handle": f"product-{product_id}",
        "product_type": "Gadgets",
        "vendor": "Dabble",
        "status": "active",
        "created_at": "2026-01-01T00:00:00+05:30",
        "updated_at": "2026-06-01T10:00:00+05:30",
        "variants": [
            {"id": product_id * 10, "sku": f"SKU-{product_id}", "price": "649.50",
             "inventory_item_id": product_id * 100},
        ],
    }
    payload.update(overrides)
    return payload


def collection_payload(collection_id: int, **overrides: Any) -> dict[str, Any]:
    """A minimal but realistic Shopify custom_collection payload."""
    payload: dict[str, Any] = {
        "id": collection_id,
        "title": f"Collection {collection_id}",
        "handle": f"collection-{collection_id}",
        "updated_at": "2026-06-02T09:00:00+05:30",
        "published_at": "2026-01-01T00:00:00+05:30",
    }
    payload.update(overrides)
    return payload


def inventory_payload(item_id: int, location_id: int, **overrides: Any) -> dict[str, Any]:
    """A minimal but realistic Shopify inventory_level payload."""
    payload: dict[str, Any] = {
        "inventory_item_id": item_id,
        "location_id": location_id,
        "available": 7,
        "updated_at": "2026-06-03T08:00:00+05:30",
    }
    payload.update(overrides)
    return payload
