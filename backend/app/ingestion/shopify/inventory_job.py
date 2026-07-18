"""Shopify inventory-levels ingestion job.

Streams the Admin API's ``inventory_levels`` endpoint into ``raw.raw_shopify_inventory_levels``.

Two things make this job different from products/collections:

**It cannot be streamed bare.** Shopify rejects ``inventory_levels.json`` unless the request filters by
``location_ids`` or ``inventory_item_ids`` (max 50 each). So the job resolves locations first — from
``ShopifyConnectorConfig.location_ids`` when given, otherwise discovered from ``/locations.json``.

**It is a snapshot, not a stream of events.** Shopify reports only *current* stock, with no history.
The row key is therefore ``(inventory_item_id, location_id, snapshot_date)`` and the date is stamped by
us: re-running on the same day updates that day's reading, and a new day accumulates a new one. That is
what turns a mutable source into the history the analytics layer needs. Because every run wants a
complete picture of the day, this job does **not** advance a watermark — it always reads all locations.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any

from loguru import logger

from app.db.models.raw.shopify_inventory import RawShopifyInventoryLevel
from app.dto.shopify import ShopifyInventoryLevelDTO
from app.exceptions import ConnectorException
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import (
    SHOPIFY_MAX_INVENTORY_LOCATION_IDS,
    ShopifyConnectorConfig,
)
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.mappers.shopify import ShopifyInventoryLevelMapper
from app.repositories.generic import GenericRepository
from app.repositories.upsert import UpsertSpec


class ShopifyInventoryJob(ShopifyStreamingJob[ShopifyInventoryLevelDTO]):
    """Streams Shopify inventory levels into the raw layer as a dated snapshot."""

    entity = "inventory_levels"
    config: ShopifyConnectorConfig

    #: Resolved once per run so every page of one run shares a single date (see `snapshot_date`).
    _snapshot_date: date | None = None

    @property
    def root_key(self) -> str:
        return "inventory_levels"

    def endpoint_path(self) -> str:
        return self.endpoints.inventory_levels

    @property
    def snapshot_date(self) -> date:
        """The date stamped on this run's rows; resolved once so pages cannot straddle two dates."""
        if self._snapshot_date is None:
            self._snapshot_date = self.config.inventory_snapshot_date or datetime.now(UTC).date()
        return self._snapshot_date

    def resolve_location_ids(self) -> list[int]:
        """Return the locations to read stock for, discovering them if not configured.

        Shopify will not serve ``inventory_levels`` without this filter, so an empty result is a hard
        error rather than an empty sync — silently writing nothing would look like "no stock".
        """
        if self.config.location_ids:
            return list(self.config.location_ids)

        records = self.client.get_records(self.endpoints.locations, root_key="locations")
        location_ids = [
            int(record["id"])
            for record in records
            if isinstance(record, dict) and record.get("id") is not None
        ]
        if not location_ids:
            raise ConnectorException(
                "Shopify returned no locations; inventory_levels cannot be queried without one."
            )
        logger.info("Discovered {} Shopify location(s) for inventory.", len(location_ids))
        return location_ids

    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        """Scope the first page to the resolved locations.

        No ``updated_at_min``: a snapshot must cover every location every run, and filtering by
        change would leave the day's picture full of holes.
        """
        location_ids = self.resolve_location_ids()
        if len(location_ids) > SHOPIFY_MAX_INVENTORY_LOCATION_IDS:
            raise ConnectorException(
                f"Shopify accepts at most {SHOPIFY_MAX_INVENTORY_LOCATION_IDS} location_ids per "
                f"inventory_levels request, but {len(location_ids)} were resolved. Narrow the set "
                f"via ShopifyConnectorConfig.location_ids and run the job once per group."
            )
        return {
            "limit": self.config.page_size,
            "location_ids": ",".join(str(i) for i in location_ids),
        }

    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        """Validate, map, and upsert one page of inventory levels inside the caller's transaction."""
        if not records:
            return
        dtos = [ShopifyInventoryLevelDTO.model_validate(record) for record in records]
        rows = ShopifyInventoryLevelMapper.to_rows(dtos, snapshot_date=self.snapshot_date)
        repo = GenericRepository(self.session, RawShopifyInventoryLevel)
        # Matches uq_raw_shopify_inventory_item_location_date: one reading per item/location/day.
        spec = UpsertSpec(
            conflict_columns=("shopify_inventory_item_id", "location_id", "snapshot_date")
        )
        statistics.add_inserted(repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size))
