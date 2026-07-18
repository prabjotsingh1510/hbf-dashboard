"""Shopify refunds ingestion job.

Streams orders and reads each one's ``/orders/{id}/refunds.json`` into ``raw.raw_shopify_refunds``.

**This overlaps with the orders sync, deliberately.** Shopify embeds a ``refunds`` array in
``orders.json``, so ``ShopifyOrdersJob`` already writes refunds for every order it ingests, and in the
normal case this job re-reads the same data. It is kept as an explicit, independently runnable path
because it is the *dedicated* endpoint (authoritative), and because it lets refunds be re-synced or
repaired without re-ingesting orders. Both paths share one mapper and UPSERT on
``shopify_refund_id``, so running either — or both — converges on identical rows (ADR-003).

The cost is real: one request per order (see :class:`ShopifyPerOrderJob`). For a routine incremental
window that is cheap; for a full historical backfill the orders sync alone already captures refunds,
so this job can be skipped with ``--entities`` if the extra reads are not wanted.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.db.models.raw.shopify_refund import RawShopifyRefund
from app.dto.shopify import ShopifyRefundDTO
from app.ingestion.shopify.per_order_job import ShopifyPerOrderJob
from app.mappers.shopify import ShopifyRefundMapper


class ShopifyRefundsJob(ShopifyPerOrderJob[ShopifyRefundDTO]):
    """Writes each order's refunds into the raw layer from the dedicated endpoint."""

    entity = "refunds"

    @property
    def child_model(self) -> type[Any]:
        return RawShopifyRefund

    @property
    def child_root_key(self) -> str:
        return "refunds"

    @property
    def child_conflict_column(self) -> str:
        return "shopify_refund_id"

    def child_endpoint(self, shopify_order_id: int) -> str:
        return self.endpoints.refunds(shopify_order_id)

    def map_child_rows(self, records: Sequence[Any], *, order_id: int) -> list[dict[str, Any]]:
        dtos = [ShopifyRefundDTO.model_validate(record) for record in records]
        return ShopifyRefundMapper.to_rows(dtos, order_id=order_id)
