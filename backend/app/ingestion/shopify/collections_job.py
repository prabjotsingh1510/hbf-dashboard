"""Shopify collections ingestion job.

Streams the Admin API's ``custom_collections`` endpoint into ``raw.raw_shopify_collections``.

**Custom collections only.** Shopify splits collections across two endpoints — ``custom_collections``
(manually curated) and ``smart_collections`` (rule-based) — and the endpoint registry deliberately
points at the custom one as the common case. ``ShopifyStreamingJob`` streams exactly one endpoint per
job, so smart collections are a sibling job rather than a branch inside this one. ``collection_type``
records which flavour each row came from, so both can coexist in the table when that job is added.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from app.db.models.raw.shopify_collection import RawShopifyCollection
from app.dto.shopify import ShopifyCollectionDTO
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.mappers.shopify import ShopifyCollectionMapper
from app.repositories.generic import GenericRepository
from app.repositories.upsert import UpsertSpec

#: Value stamped on rows this job writes; `smart` is reserved for the sibling job.
COLLECTION_TYPE_CUSTOM = "custom"


class ShopifyCollectionsJob(ShopifyStreamingJob[ShopifyCollectionDTO]):
    """Streams Shopify custom collections into the raw layer, one page per transaction."""

    entity = "collections"
    config: ShopifyConnectorConfig

    @property
    def root_key(self) -> str:
        # The envelope key follows the endpoint, not our entity name.
        return "custom_collections"

    def endpoint_path(self) -> str:
        return self.endpoints.collections

    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": self.config.page_size}
        updated_at_min = checkpoint.watermark or self.config.updated_at_min
        if updated_at_min is not None:
            params["updated_at_min"] = updated_at_min.isoformat()
        if self.config.updated_at_max is not None:
            params["updated_at_max"] = self.config.updated_at_max.isoformat()
        return params

    def extract_watermark(self, records: Sequence[Any]) -> datetime | None:
        seen = [
            datetime.fromisoformat(record["updated_at"])
            for record in records
            if isinstance(record, dict) and record.get("updated_at")
        ]
        return max(seen) if seen else None

    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        if not records:
            return
        dtos = [ShopifyCollectionDTO.model_validate(record) for record in records]
        rows = ShopifyCollectionMapper.to_rows(dtos, collection_type=COLLECTION_TYPE_CUSTOM)
        repo = GenericRepository(self.session, RawShopifyCollection)
        spec = UpsertSpec(conflict_columns=("shopify_collection_id",))
        statistics.add_inserted(repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size))
