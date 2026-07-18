"""Shopify products ingestion job.

Streams the Admin API's ``products`` endpoint into ``raw.raw_shopify_products``. One product is one
row; the whole payload — variants included — is kept verbatim in ``source_payload``, because the
schema has no variant table yet (``raw_shopify_product_variants`` is deferred, ADR-018) and raw must
stay replayable.

Scope is raw ingestion only: no cleaning, no catalogue normalization, no KPIs.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from app.db.models.raw.shopify_product import RawShopifyProduct
from app.dto.shopify import ShopifyProductDTO
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.mappers.shopify import ShopifyProductMapper
from app.repositories.generic import GenericRepository
from app.repositories.upsert import UpsertSpec


class ShopifyProductsJob(ShopifyStreamingJob[ShopifyProductDTO]):
    """Streams Shopify products into the raw layer, one page per transaction."""

    entity = "products"
    config: ShopifyConnectorConfig

    @property
    def root_key(self) -> str:
        return "products"

    def endpoint_path(self) -> str:
        return self.endpoints.products

    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        """Scope the first page; a stored watermark beats the configured floor."""
        params: dict[str, Any] = {"limit": self.config.page_size}
        if self.config.product_status is not None:
            params["status"] = self.config.product_status
        updated_at_min = checkpoint.watermark or self.config.updated_at_min
        if updated_at_min is not None:
            params["updated_at_min"] = updated_at_min.isoformat()
        if self.config.updated_at_max is not None:
            params["updated_at_max"] = self.config.updated_at_max.isoformat()
        return params

    def extract_watermark(self, records: Sequence[Any]) -> datetime | None:
        """The newest ``updated_at`` on the page, so the next run only asks for what changed."""
        seen = [
            datetime.fromisoformat(record["updated_at"])
            for record in records
            if isinstance(record, dict) and record.get("updated_at")
        ]
        return max(seen) if seen else None

    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        """Validate, map, and upsert one page of products inside the caller's transaction."""
        if not records:
            return
        dtos = [ShopifyProductDTO.model_validate(record) for record in records]
        rows = ShopifyProductMapper.to_rows(dtos)
        repo = GenericRepository(self.session, RawShopifyProduct)
        spec = UpsertSpec(conflict_columns=("shopify_product_id",))
        statistics.add_inserted(repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size))
