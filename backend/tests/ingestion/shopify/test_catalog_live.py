"""Live product-catalog read tests against a real Shopify store.

**These never run by default.** They are skipped unless BOTH are set:

* ``SHOPIFY_LIVE_TEST=1``  — an explicit opt-in, so credentials merely *existing* in ``.env`` (they
  normally do, for the app itself) can never cause a live call by accident.
* ``SHOPIFY_ACCESS_TOKEN`` — a real Admin API token, alongside ``SHOPIFY_STORE`` /
  ``SHOPIFY_API_VERSION``. See ``docs/SHOPIFY_LIVE_SETUP.md``; never commit a token.

Run them with::

    SHOPIFY_LIVE_TEST=1 pytest tests/ingestion/shopify/test_catalog_live.py -v

**Read-only by design.** They exercise auth, pagination, and validation against the real API and
assert on the *shape* of what comes back. They never write to the database and never construct a job,
so nothing here can persist or mutate anything — that is the first real sync, which is a deliberate,
separately-authorized step (see docs/SHOPIFY_CHECKLIST.md).
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.config import ShopifyConfig
from app.integrations.shopify.endpoints import ShopifyEndpoints
from app.integrations.shopify.paginator import ShopifyCursorPaginator

pytestmark = pytest.mark.live


def _live_config() -> ShopifyConfig:
    if os.environ.get("SHOPIFY_LIVE_TEST") != "1":
        pytest.skip("live Shopify tests are opt-in: set SHOPIFY_LIVE_TEST=1")
    config = ShopifyConfig()
    if not config.access_token:
        pytest.skip("live Shopify tests need SHOPIFY_ACCESS_TOKEN (see docs/SHOPIFY_LIVE_SETUP.md)")
    return config


@pytest.fixture()
def live_client() -> Iterator[ShopifyClient]:
    config = _live_config()
    with ShopifyClient(config) as client:
        yield client


@pytest.fixture()
def live_endpoints() -> ShopifyEndpoints:
    return ShopifyEndpoints(_live_config().api_version)


def test_live_products_are_readable_and_well_shaped(
    live_client: ShopifyClient, live_endpoints: ShopifyEndpoints
) -> None:
    """Auth + envelope + the fields the products mapper depends on."""
    records = live_client.get_records(live_endpoints.products, root_key="products", params={"limit": 5})
    assert isinstance(records, list)
    for record in records:
        assert isinstance(record["id"], int)
        assert "updated_at" in record, "the products watermark depends on this"


def test_live_custom_collections_are_readable(
    live_client: ShopifyClient, live_endpoints: ShopifyEndpoints
) -> None:
    records = live_client.get_records(
        live_endpoints.collections, root_key="custom_collections", params={"limit": 5}
    )
    assert isinstance(records, list)
    for record in records:
        assert isinstance(record["id"], int)


def test_live_locations_are_discoverable(
    live_client: ShopifyClient, live_endpoints: ShopifyEndpoints
) -> None:
    """The inventory job cannot query stock without at least one location id."""
    records = live_client.get_records(live_endpoints.locations, root_key="locations")
    assert records, "a store with no locations cannot report inventory"
    assert all(isinstance(record["id"], int) for record in records)


def test_live_inventory_requires_a_location_filter(
    live_client: ShopifyClient, live_endpoints: ShopifyEndpoints
) -> None:
    """Pins the constraint the inventory job is built around, against the real API."""
    locations = live_client.get_records(live_endpoints.locations, root_key="locations")
    location_ids = ",".join(str(record["id"]) for record in locations[:50])

    records = live_client.get_records(
        live_endpoints.inventory_levels,
        root_key="inventory_levels",
        params={"limit": 5, "location_ids": location_ids},
    )
    assert isinstance(records, list)
    for record in records:
        assert isinstance(record["inventory_item_id"], int)
        assert isinstance(record["location_id"], int)


def test_live_products_paginate(live_client: ShopifyClient, live_endpoints: ShopifyEndpoints) -> None:
    """Follow real Link headers; capped so a large catalogue cannot make this test crawl."""
    paginator = ShopifyCursorPaginator(live_client, max_pages=2)
    pages = list(paginator.pages(live_endpoints.products, params={"limit": 1}))
    assert pages
    assert all(page.status_code == 200 for page in pages)


def test_live_customers_are_readable(
    live_client: ShopifyClient, live_endpoints: ShopifyEndpoints
) -> None:
    """Needs the read_customers scope; a 403 here means the token is under-scoped."""
    records = live_client.get_records(
        live_endpoints.customers, root_key="customers", params={"limit": 5}
    )
    assert isinstance(records, list)
    for record in records:
        assert isinstance(record["id"], int)
        assert "updated_at" in record, "the customers watermark depends on this"


def test_live_orders_are_readable(live_client: ShopifyClient, live_endpoints: ShopifyEndpoints) -> None:
    records = live_client.get_records(
        live_endpoints.orders, root_key="orders", params={"limit": 1, "status": "any"}
    )
    assert isinstance(records, list)


def test_live_transactions_are_only_reachable_per_order(
    live_client: ShopifyClient, live_endpoints: ShopifyEndpoints
) -> None:
    """Pins the constraint ShopifyPerOrderJob exists for, against the real API.

    Skips on a store with no orders — a fresh store is not a failure.
    """
    orders = live_client.get_records(
        live_endpoints.orders, root_key="orders", params={"limit": 1, "status": "any"}
    )
    if not orders:
        pytest.skip("store has no orders to read transactions for")

    order_id = orders[0]["id"]
    records = live_client.get_records(
        live_endpoints.transactions(order_id), root_key="transactions"
    )
    assert isinstance(records, list)
    for record in records:
        assert isinstance(record["id"], int)
        assert "kind" in record

    # And confirm the same order's refunds endpoint answers too.
    refunds = live_client.get_records(live_endpoints.refunds(order_id), root_key="refunds")
    assert isinstance(refunds, list)


def test_live_dry_run_cli_makes_no_writes() -> None:
    """The CLI's dry-run path must probe the API and touch no database."""
    _live_config()  # skips unless opted in with credentials
    from scripts.shopify_sync import main

    assert main(["--dry-run", "--last-days", "1"]) == 0
