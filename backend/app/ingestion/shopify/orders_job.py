"""Shopify orders ingestion job.

Streams the Admin API's ``orders`` endpoint into the raw layer. One order payload fans out into five
raw tables — the order header, the customer it references, and the line items / refunds /
transactions nested inside it — all written within the page's single transaction, so a page is
all-or-nothing.

Scope is raw ingestion only: no cleaning, no classification, no KPIs (those are the transform and
business-logic milestones). Revenue's source of truth starts here, so nothing is dropped silently —
an unresolvable order link raises rather than writing an orphan.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select

from app.db.models.raw.shopify_customer import RawShopifyCustomer
from app.db.models.raw.shopify_line_item import RawShopifyLineItem
from app.db.models.raw.shopify_order import RawShopifyOrder
from app.db.models.raw.shopify_refund import RawShopifyRefund
from app.db.models.raw.shopify_transaction import RawShopifyTransaction
from app.dto.shopify import ShopifyOrderDTO
from app.exceptions import MappingException
from app.ingestion.checkpoint import Checkpoint
from app.ingestion.results import SyncStatistics
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.mappers.shopify import ORDER_LINK_KEY, ShopifyOrderMapper
from app.repositories.generic import GenericRepository
from app.repositories.upsert import ConflictAction, UpsertSpec


class ShopifyOrdersJob(ShopifyStreamingJob[ShopifyOrderDTO]):
    """Streams Shopify orders (and the entities embedded in them) into ``raw.raw_shopify_*``."""

    entity = "orders"
    config: ShopifyConnectorConfig

    @property
    def root_key(self) -> str:
        return "orders"

    def endpoint_path(self) -> str:
        return self.endpoints.orders

    def initial_params(self, checkpoint: Checkpoint) -> dict[str, Any]:
        """Scope the first page: a stored watermark beats the configured floor, so a routine run only
        asks Shopify for what changed since the last successful sync."""
        params: dict[str, Any] = {
            "status": self.config.order_status,
            "limit": self.config.page_size,
        }
        updated_at_min = checkpoint.watermark or self.config.updated_at_min
        if updated_at_min is not None:
            params["updated_at_min"] = updated_at_min.isoformat()
        if self.config.updated_at_max is not None:
            params["updated_at_max"] = self.config.updated_at_max.isoformat()
        return params

    def extract_watermark(self, records: Sequence[Any]) -> datetime | None:
        """The newest ``updated_at`` on the page, so the next run can resume incrementally."""
        seen = [
            datetime.fromisoformat(record["updated_at"])
            for record in records
            if isinstance(record, dict) and record.get("updated_at")
        ]
        return max(seen) if seen else None

    def process_page(self, records: Sequence[Any], statistics: SyncStatistics) -> None:
        """Validate, map, and upsert one page of orders inside the caller's transaction."""
        if not records:
            return

        dtos = [ShopifyOrderDTO.model_validate(record) for record in records]
        payloads = ShopifyOrderMapper.map_orders(dtos)

        self._upsert_customers(payloads["customers"], statistics)

        if not payloads["orders"]:
            return
        self._upsert(RawShopifyOrder, payloads["orders"], "shopify_order_id", statistics)

        # Children reference the order by its surrogate key, which only exists once the order rows
        # are written — so resolve external -> internal ids before writing them.
        id_map = self._order_id_map([row["shopify_order_id"] for row in payloads["orders"]])
        for key, model, conflict_column in (
            ("line_items", RawShopifyLineItem, "shopify_line_item_id"),
            ("refunds", RawShopifyRefund, "shopify_refund_id"),
            ("transactions", RawShopifyTransaction, "shopify_transaction_id"),
        ):
            rows = payloads[key]
            if not rows:
                continue
            self._resolve_order_ids(rows, id_map)
            self._upsert(model, rows, conflict_column, statistics)

    def _upsert_customers(self, rows: list[dict[str, Any]], statistics: SyncStatistics) -> None:
        """Insert customers seen on this page, never overwriting richer existing rows.

        An order embeds only a stub of its customer (often just ``{"id": ...}``), so a DO UPDATE here
        would clobber a full record written by the dedicated customers sync with nulls. DO NOTHING
        keeps the identity without destroying data, and also tolerates the same customer appearing on
        several orders in one page.
        """
        if not rows:
            return
        deduped = list({row["shopify_customer_id"]: row for row in rows}.values())
        repo = GenericRepository(self.session, RawShopifyCustomer)
        spec = UpsertSpec(
            conflict_columns=("shopify_customer_id",), action=ConflictAction.DO_NOTHING
        )
        statistics.add_inserted(repo.bulk_upsert(deduped, spec, batch_size=self.config.batch_size))

    def _upsert(
        self,
        model: type[Any],
        rows: list[dict[str, Any]],
        conflict_column: str,
        statistics: SyncStatistics,
    ) -> None:
        """UPSERT rows by their Shopify external id (ADR-003: raw is INSERT/UPSERT only).

        PostgreSQL's rowcount for ``ON CONFLICT DO UPDATE`` counts inserts and updates together and
        cannot separate them, so the total lands in ``inserted`` — the figure this feeds is
        ``etl_runs.rows_written`` (inserted + updated), which stays correct either way.
        """
        repo = GenericRepository(self.session, model)
        spec = UpsertSpec(conflict_columns=(conflict_column,))
        statistics.add_inserted(repo.bulk_upsert(rows, spec, batch_size=self.config.batch_size))

    def _order_id_map(self, shopify_order_ids: list[int]) -> dict[int, int]:
        """Map external Shopify order ids to the internal surrogate keys just written."""
        stmt = select(RawShopifyOrder.shopify_order_id, RawShopifyOrder.id).where(
            RawShopifyOrder.shopify_order_id.in_(shopify_order_ids)
        )
        return {row.shopify_order_id: row.id for row in self.session.execute(stmt).all()}

    def _resolve_order_ids(self, rows: list[dict[str, Any]], id_map: dict[int, int]) -> None:
        """Swap each child row's external order link for the internal ``order_id``.

        Raises rather than skipping: a child whose order can't be resolved would either violate the
        NOT NULL FK or, worse, be silently dropped from the revenue source of truth.
        """
        for row in rows:
            external_id = row.pop(ORDER_LINK_KEY, None)
            internal_id = id_map.get(external_id) if external_id is not None else None
            if internal_id is None:
                raise MappingException(
                    f"Shopify order {external_id!r} could not be resolved to an internal id "
                    f"while linking its child rows."
                )
            row["order_id"] = internal_id
