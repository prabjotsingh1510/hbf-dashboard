"""Tests for the product-catalog streaming jobs (products, collections, inventory).

The streaming contract itself — per-page commits, checkpoints, resume, failure handling — is proven
once in ``test_streaming_job.py`` against ``ShopifyStreamingJob``, and these jobs inherit it rather
than reimplement it. What is tested here is what each job actually *adds*: its endpoint and params,
its DTO/mapper translation, its conflict key, and (for inventory) location resolution and snapshot
dating.

Durability assertions read from a **separate session**, so a pass means rows really committed.
No Shopify call is made — pages come from an ``httpx.MockTransport``.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.enums import SyncStatus
from app.db.models.raw.shopify_collection import RawShopifyCollection
from app.db.models.raw.shopify_inventory import RawShopifyInventoryLevel
from app.db.models.raw.shopify_product import RawShopifyProduct
from app.db.models.system.source_sync_state import SourceSyncState
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.shopify.collections_job import ShopifyCollectionsJob
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.inventory_job import ShopifyInventoryJob
from app.ingestion.shopify.products_job import ShopifyProductsJob
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from tests.ingestion.shopify.conftest import (
    API_VERSION,
    collection_payload,
    inventory_payload,
    paged_handler,
    product_payload,
)

pytestmark = pytest.mark.usefixtures("pg_engine")

PRODUCTS_PATH = f"/admin/api/{API_VERSION}/products.json"
COLLECTIONS_PATH = f"/admin/api/{API_VERSION}/custom_collections.json"
INVENTORY_PATH = f"/admin/api/{API_VERSION}/inventory_levels.json"
LOCATIONS = [{"id": 111, "name": "Warehouse"}, {"id": 222, "name": "Store"}]


def _config(**kwargs: Any) -> ShopifyConnectorConfig:
    return ShopifyConnectorConfig(source="shopify", **kwargs)


# --------------------------------------------------------------------------- products
def test_products_stream_into_the_raw_layer(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    payload = product_payload(555)
    pages = [[payload], [product_payload(556)]]
    handler = paged_handler(pages, root_key="products", path=PRODUCTS_PATH)
    job = ShopifyProductsJob(db_session, _config(), make_client(handler), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.SUCCESS
    assert result.statistics.records_processed == 2
    with session_factory() as session:
        products = list(
            session.execute(
                select(RawShopifyProduct).order_by(RawShopifyProduct.shopify_product_id)
            ).scalars()
        )
        assert [p.shopify_product_id for p in products] == [555, 556]
        first = products[0]
        assert first.title == "Product 555"
        assert first.handle == "product-555"
        assert first.product_type == "Gadgets"
        assert first.vendor == "Dabble"
        assert first.status == "active"
        assert first.source_payload == payload, "raw must keep the payload verbatim (ADR-003)"
        assert first.source_payload["variants"][0]["inventory_item_id"] == 55500


def test_products_use_the_endpoint_registry_and_scope_by_watermark(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    job = ShopifyProductsJob(
        db_session,
        _config(updated_at_min=datetime(2020, 1, 1, tzinfo=UTC), page_size=100, product_status="active"),
        make_client(paged_handler([[]], root_key="products", path=PRODUCTS_PATH)),
        endpoints,
    )
    assert job.endpoint_path() == endpoints.products == PRODUCTS_PATH

    watermark = datetime(2026, 6, 5, tzinfo=UTC)
    params = job.initial_params(Checkpoint(watermark=watermark))
    assert params["updated_at_min"] == watermark.isoformat(), "watermark beats the configured floor"
    assert params["limit"] == 100
    assert params["status"] == "active"


def test_products_advance_the_watermark_and_replay_idempotently(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [
        [
            product_payload(1, updated_at="2026-06-01T10:00:00+00:00"),
            product_payload(2, updated_at="2026-06-09T18:30:00+00:00"),
        ]
    ]
    for _ in range(2):
        with session_factory() as session:
            handler = paged_handler(pages, root_key="products", path=PRODUCTS_PATH)
            ShopifyProductsJob(session, _config(), make_client(handler), endpoints, resume=False).execute()

    with session_factory() as session:
        assert session.execute(select(func.count()).select_from(RawShopifyProduct)).scalar_one() == 2
        state = session.execute(
            select(SourceSyncState).where(SourceSyncState.entity == "products")
        ).scalar_one()
        assert state.watermark == datetime(2026, 6, 9, 18, 30, tzinfo=UTC)
        assert state.cursor is None


# --------------------------------------------------------------------------- collections
def test_collections_stream_and_are_stamped_custom(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    payload = collection_payload(9001)
    handler = paged_handler([[payload]], root_key="custom_collections", path=COLLECTIONS_PATH)
    job = ShopifyCollectionsJob(db_session, _config(), make_client(handler), endpoints)

    assert job.execute().status is SyncStatus.SUCCESS
    with session_factory() as session:
        collection = session.execute(select(RawShopifyCollection)).scalar_one()
        assert collection.shopify_collection_id == 9001
        assert collection.title == "Collection 9001"
        assert collection.handle == "collection-9001"
        assert collection.collection_type == "custom", "the endpoint decides the flavour"
        assert collection.source_payload == payload


def test_collections_read_the_custom_collections_envelope(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """The envelope key follows Shopify's endpoint, not our entity name."""
    job = ShopifyCollectionsJob(
        db_session,
        _config(),
        make_client(paged_handler([[]], root_key="custom_collections", path=COLLECTIONS_PATH)),
        endpoints,
    )
    assert job.entity == "collections"
    assert job.root_key == "custom_collections"
    assert job.endpoint_path() == endpoints.collections


# --------------------------------------------------------------------------- inventory
def test_inventory_discovers_locations_and_filters_by_them(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Shopify refuses inventory_levels without a location filter, so the job must resolve one."""
    pages = [[inventory_payload(2001, 111), inventory_payload(2002, 222)]]
    handler = paged_handler(
        pages, root_key="inventory_levels", path=INVENTORY_PATH, locations=LOCATIONS
    )
    job = ShopifyInventoryJob(db_session, _config(), make_client(handler), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.SUCCESS
    calls = handler.calls  # type: ignore[attr-defined]
    assert calls[0].endswith("/locations.json"), "locations must be resolved before inventory"
    assert "location_ids=111%2C222" in calls[1] or "location_ids=111,222" in calls[1]
    with session_factory() as session:
        levels = list(session.execute(select(RawShopifyInventoryLevel)).scalars())
        assert {level.shopify_inventory_item_id for level in levels} == {2001, 2002}
        assert {level.location_id for level in levels} == {111, 222}
        assert all(level.available == 7 for level in levels)
        assert all(level.shopify_variant_id is None for level in levels), (
            "Shopify keys inventory by item, not variant; the link is resolved downstream"
        )


def test_inventory_uses_configured_locations_without_discovery(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    handler = paged_handler(
        [[inventory_payload(2001, 333)]], root_key="inventory_levels", path=INVENTORY_PATH
    )
    job = ShopifyInventoryJob(db_session, _config(location_ids=[333]), make_client(handler), endpoints)

    assert job.execute().status is SyncStatus.SUCCESS
    calls = handler.calls  # type: ignore[attr-defined]
    assert not any("/locations.json" in call for call in calls), "configured ids skip discovery"


def test_inventory_stamps_one_snapshot_date_and_upserts_that_day(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Re-reading the same day updates that day's reading rather than duplicating it."""
    day = date(2026, 6, 10)
    for available in (7, 3):
        with session_factory() as session:
            handler = paged_handler(
                [[inventory_payload(2001, 111, available=available)]],
                root_key="inventory_levels",
                path=INVENTORY_PATH,
            )
            ShopifyInventoryJob(
                session,
                _config(location_ids=[111], inventory_snapshot_date=day),
                make_client(handler),
                endpoints,
                resume=False,
            ).execute()

    with session_factory() as session:
        level = session.execute(select(RawShopifyInventoryLevel)).scalar_one()
        assert level.snapshot_date == day
        assert level.available == 3, "same item/location/day is one row, updated in place"


def test_inventory_accumulates_history_across_days(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """A new day is a new row — that is how a mutable source becomes history."""
    for day, available in ((date(2026, 6, 10), 7), (date(2026, 6, 11), 4)):
        with session_factory() as session:
            handler = paged_handler(
                [[inventory_payload(2001, 111, available=available)]],
                root_key="inventory_levels",
                path=INVENTORY_PATH,
            )
            ShopifyInventoryJob(
                session,
                _config(location_ids=[111], inventory_snapshot_date=day),
                make_client(handler),
                endpoints,
                resume=False,
            ).execute()

    with session_factory() as session:
        levels = list(
            session.execute(
                select(RawShopifyInventoryLevel).order_by(RawShopifyInventoryLevel.snapshot_date)
            ).scalars()
        )
    assert [(level.snapshot_date, level.available) for level in levels] == [
        (date(2026, 6, 10), 7),
        (date(2026, 6, 11), 4),
    ]


def test_inventory_snapshot_date_is_resolved_once_per_run(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Pages of one run must share a date, or a run crossing midnight would split its snapshot."""
    job = ShopifyInventoryJob(
        db_session,
        _config(location_ids=[111]),
        make_client(paged_handler([[]], root_key="inventory_levels", path=INVENTORY_PATH)),
        endpoints,
    )
    first = job.snapshot_date
    assert first is job.snapshot_date
    assert first == datetime.now(UTC).date()


def test_inventory_refuses_when_the_store_reports_no_locations(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """No locations means no query is possible; failing loudly beats writing 'no stock'."""
    handler = paged_handler([[]], root_key="inventory_levels", path=INVENTORY_PATH, locations=[])
    job = ShopifyInventoryJob(db_session, _config(), make_client(handler), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.FAILED
    assert "no locations" in (result.error_message or "").lower()


def test_inventory_refuses_more_locations_than_shopify_allows(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    too_many = [{"id": i} for i in range(1, 52)]  # 51 > Shopify's cap of 50
    handler = paged_handler(
        [[]], root_key="inventory_levels", path=INVENTORY_PATH, locations=too_many
    )
    job = ShopifyInventoryJob(db_session, _config(), make_client(handler), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.FAILED
    assert "50 location_ids" in (result.error_message or "")


def test_inventory_does_not_advance_a_watermark(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """A snapshot needs every location every run; an incremental filter would leave holes."""
    job = ShopifyInventoryJob(
        db_session,
        _config(location_ids=[111]),
        make_client(paged_handler([[]], root_key="inventory_levels", path=INVENTORY_PATH)),
        endpoints,
    )
    assert job.extract_watermark([inventory_payload(2001, 111)]) is None
    assert "updated_at_min" not in job.initial_params(Checkpoint(watermark=datetime.now(UTC)))


# --------------------------------------------------------------------------- shared contract
@pytest.mark.parametrize(
    ("job_class", "root_key", "entity"),
    [
        (ShopifyProductsJob, "products", "products"),
        (ShopifyCollectionsJob, "custom_collections", "collections"),
        (ShopifyInventoryJob, "inventory_levels", "inventory_levels"),
    ],
)
def test_catalog_jobs_inherit_the_streaming_contract(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
    job_class: type[Any],
    root_key: str,
    entity: str,
) -> None:
    """Each job is a ShopifyStreamingJob and reuses it rather than reimplementing persistence."""
    from app.ingestion.shopify.streaming_job import ShopifyStreamingJob

    job = job_class(db_session, _config(location_ids=[111]), make_client(paged_handler([[]])), endpoints)
    assert isinstance(job, ShopifyStreamingJob)
    assert job.root_key == root_key
    assert job.entity == entity
    with pytest.raises(NotImplementedError, match="process_page"):
        job.fetch()


def test_catalog_jobs_checkpoint_and_resume_independently(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Checkpoints are keyed (source, entity), so one entity's progress never disturbs another's."""
    with session_factory() as session:
        ShopifyProductsJob(
            session,
            _config(),
            make_client(paged_handler([[product_payload(1)]], root_key="products", path=PRODUCTS_PATH)),
            endpoints,
        ).execute()
    with session_factory() as session:
        ShopifyCollectionsJob(
            session,
            _config(),
            make_client(
                paged_handler([[collection_payload(1)]], root_key="custom_collections", path=COLLECTIONS_PATH)
            ),
            endpoints,
        ).execute()

    with session_factory() as session:
        entities = {
            state.entity: state
            for state in session.execute(select(SourceSyncState)).scalars()
        }
    assert set(entities) == {"products", "collections"}
    assert all(state.cursor is None for state in entities.values())
    assert all(state.source == "shopify" for state in entities.values())


def test_products_page_failure_keeps_earlier_pages_and_a_resume_cursor(
    db_session: Session,
    session_factory: sessionmaker[Session],
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    """Inherited per-page durability, exercised through a catalog job."""
    pages = [[product_payload(1)], [product_payload(2)], [product_payload(3)]]
    handler = paged_handler(pages, root_key="products", path=PRODUCTS_PATH, fail_on=3)
    job = ShopifyProductsJob(db_session, _config(), make_client(handler), endpoints)

    result = job.execute()

    assert result.status is SyncStatus.FAILED
    with session_factory() as session:
        ids = list(
            session.execute(
                select(RawShopifyProduct.shopify_product_id).order_by(RawShopifyProduct.shopify_product_id)
            ).scalars()
        )
        state = session.execute(select(SourceSyncState)).scalar_one()
    assert ids == [1, 2], "pages 1-2 committed; page 3 rolled back"
    assert state.is_resumable and state.pages_completed == 2


def test_catalog_job_metrics_are_aggregated(
    db_session: Session,
    make_client: Callable[..., ShopifyClient],
    endpoints: ShopifyEndpoints,
) -> None:
    pages = [[product_payload(1), product_payload(2)], [product_payload(3)]]
    job = ShopifyProductsJob(
        db_session,
        _config(),
        make_client(paged_handler(pages, root_key="products", path=PRODUCTS_PATH)),
        endpoints,
    )

    job.execute()

    assert job.metrics.records_downloaded == 3
    assert job.metrics.pages == 2
    assert job.metrics.api_calls == 2
    assert job.metrics.errors == 0
