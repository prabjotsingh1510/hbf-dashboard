"""Streaming base for Shopify entities that are only reachable *per order*.

Shopify serves refunds and transactions from ``/orders/{id}/refunds.json`` and
``/orders/{id}/transactions.json`` — there is no top-level, cursor-paginated list of either. So a job
for them cannot simply point :class:`ShopifyStreamingJob` at one endpoint.

Rather than invent a parallel abstraction, this **extends** the streaming job: the stream is still a
single cursor-paginated endpoint — ``orders`` — and each page fans out one sub-request per order. Every
guarantee therefore still comes from :class:`ShopifyStreamingJob` unchanged: per-page transactions,
checkpoints written inside the page's transaction, resume, retry, and metrics. The checkpoint cursor
walks *orders*, so a resumed run picks up at the first order page whose children were not committed.

**Orders must be ingested first.** ``raw_shopify_refunds.order_id`` and
``raw_shopify_transactions.order_id`` are NOT NULL foreign keys to ``raw_shopify_orders.id``, so a
child can only be written once its order exists. ``ShopifyConnector`` guarantees the ordering; when an
order is genuinely absent (e.g. the orders sync used a narrower window) its children are **skipped and
counted**, never dropped silently — ``SyncStatistics.skipped`` and the log record exactly how many.

Cost: this is an N+1 read — one page of orders plus one request per order. That is inherent to
Shopify's REST design, not a choice; the GraphQL/bulk seam reserved in the endpoint registry is the
eventual answer for large backfills.

Because those sub-requests happen inside the page's transaction (that is what makes a page atomic),
the page size here is deliberately smaller than the streaming default — see
``ShopifyConnectorConfig.per_order_page_size``. At Shopify's ~2 req/s a 250-order page would hold one
transaction open for minutes; a smaller page keeps each unit of work short.
"""

from __future__ import annotations

from abc import abstractmethod
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from loguru import logger
from sqlalchemy import select

from app.db.models.raw.shopify_order import RawShopifyOrder
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.streaming_job import DTOT, ShopifyStreamingJob
from app.repositories.generic import GenericRepository
from app.repositories.upsert import UpsertSpec


class ShopifyPerOrderJob(ShopifyStreamingJob[DTOT]):
    """Streams orders as the driver, writing one child entity fetched per order."""

    config: ShopifyConnectorConfig

    #: The order stream drives this job; the child entity is fetched per order below.
    @property
    def root_key(self) -> str:
        return "orders"

    def endpoint_path(self) -> str:
        return self.endpoints.orders

    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        """Scope the *order* stream — the same window the orders sync itself uses."""
        params: dict[str, Any] = {
            "status": self.config.order_status,
            # Deliberately not `page_size`: every order on a page costs a sub-request made inside the
            # page's transaction, so a smaller page keeps that transaction short.
            "limit": self.config.per_order_page_size,
        }
        updated_at_min = checkpoint.watermark or self.config.updated_at_min
        if updated_at_min is not None:
            params["updated_at_min"] = updated_at_min.isoformat()
        if self.config.updated_at_max is not None:
            params["updated_at_max"] = self.config.updated_at_max.isoformat()
        return params

    def extract_watermark(self, records: Sequence[Any]) -> datetime | None:
        """The newest order ``updated_at`` on the page — a refund or capture bumps its order."""
        seen = [
            datetime.fromisoformat(record["updated_at"])
            for record in records
            if isinstance(record, dict) and record.get("updated_at")
        ]
        return max(seen) if seen else None

    # ------------------------------------------------------------------ subclass hooks
    @property
    @abstractmethod
    def child_model(self) -> type[Any]:
        """The raw model this job writes."""

    @property
    @abstractmethod
    def child_root_key(self) -> str:
        """Envelope key of the per-order sub-response (e.g. ``"transactions"``)."""

    @property
    @abstractmethod
    def child_conflict_column(self) -> str:
        """External-id column the child UPSERTs on."""

    @abstractmethod
    def child_endpoint(self, shopify_order_id: int) -> str:
        """The per-order path serving this child (from the endpoint registry)."""

    @abstractmethod
    def map_child_rows(self, records: Sequence[Any], *, order_id: int) -> list[dict[str, Any]]:
        """Map the sub-response to column rows, linked to the order's internal id."""

    # ------------------------------------------------------------------ execution
    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        """For each order on the page, fetch and persist its children in one transaction."""
        if not records:
            return

        external_ids = [
            int(record["id"])
            for record in records
            if isinstance(record, dict) and record.get("id") is not None
        ]
        id_map = self._order_id_map(external_ids)

        missing = [external_id for external_id in external_ids if external_id not in id_map]
        if missing:
            statistics.add_skipped(len(missing))
            logger.warning(
                "Skipping {} order(s) absent from raw_shopify_orders while syncing '{}'; "
                "run the orders job over the same window first. First few: {}",
                len(missing),
                self.entity,
                missing[:5],
            )

        rows: list[dict[str, Any]] = []
        for external_id in external_ids:
            order_id = id_map.get(external_id)
            if order_id is None:
                continue
            child_records = self.client.get_records(
                self.child_endpoint(external_id), root_key=self.child_root_key
            )
            if child_records:
                rows.extend(self.map_child_rows(child_records, order_id=order_id))

        if not rows:
            return
        repo = GenericRepository(self.session, self.child_model)
        spec = UpsertSpec(conflict_columns=(self.child_conflict_column,))
        statistics.add_inserted(repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size))

    def _order_id_map(self, shopify_order_ids: list[int]) -> dict[int, int]:
        """Map external Shopify order ids to the internal surrogate keys already in raw."""
        if not shopify_order_ids:
            return {}
        stmt = select(RawShopifyOrder.shopify_order_id, RawShopifyOrder.id).where(
            RawShopifyOrder.shopify_order_id.in_(shopify_order_ids)
        )
        return {row.shopify_order_id: row.id for row in self.session.execute(stmt).all()}


__all__ = ["ShopifyPerOrderJob"]
