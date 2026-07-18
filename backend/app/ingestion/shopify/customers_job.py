"""Shopify customers ingestion job.

Streams the Admin API's ``customers`` endpoint into ``raw.raw_shopify_customers``.

This is the **authoritative** customer path. Orders embed only a stub of their customer (often just
``{"id": …}``), which ``ShopifyOrdersJob`` inserts with DO NOTHING precisely so it can never overwrite
a full record with nulls. This job UPSERTs the complete payload, so running it after orders fills the
stubs in — and running orders again afterwards cannot undo that.

``orders_count`` and ``total_spent`` are captured verbatim but are platform-reported and untrusted
(ADR-001); the analytics layer recomputes them from cleaned order data.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from app.db.models.raw.shopify_customer import RawShopifyCustomer
from app.dto.shopify import ShopifyCustomerDTO
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.mappers.shopify import ShopifyCustomerMapper
from app.repositories.generic import GenericRepository
from app.repositories.upsert import UpsertSpec


class ShopifyCustomersJob(ShopifyStreamingJob[ShopifyCustomerDTO]):
    """Streams Shopify customers into the raw layer, one page per transaction."""

    entity = "customers"
    config: ShopifyConnectorConfig

    @property
    def root_key(self) -> str:
        return "customers"

    def endpoint_path(self) -> str:
        return self.endpoints.customers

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
        dtos = [ShopifyCustomerDTO.model_validate(record) for record in records]
        rows = ShopifyCustomerMapper.to_rows(dtos)
        repo = GenericRepository(self.session, RawShopifyCustomer)
        spec = UpsertSpec(conflict_columns=("shopify_customer_id",))
        statistics.add_inserted(repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size))
