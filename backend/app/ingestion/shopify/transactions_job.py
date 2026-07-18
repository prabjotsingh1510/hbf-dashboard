"""Shopify transactions ingestion job.

Streams orders and reads each one's ``/orders/{id}/transactions.json`` into
``raw.raw_shopify_transactions``. Transactions are **not** embedded in ``orders.json``, so this is the
only way to obtain them — which is why ``ShopifyOrdersJob``'s transaction branch stays empty in
practice and this job exists.

Gateway-level sale/refund/void/authorization events are what let the analytics layer reconcile an
order's ``financial_status`` against money actually moved, so this is the settlement source of truth.

All streaming behaviour is inherited — see :class:`ShopifyPerOrderJob`.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.db.models.raw.shopify_transaction import RawShopifyTransaction
from app.dto.shopify import ShopifyTransactionDTO
from app.ingestion.shopify.per_order_job import ShopifyPerOrderJob
from app.mappers.shopify import ShopifyTransactionMapper


class ShopifyTransactionsJob(ShopifyPerOrderJob[ShopifyTransactionDTO]):
    """Writes each order's gateway transactions into the raw layer."""

    entity = "transactions"

    @property
    def child_model(self) -> type[Any]:
        return RawShopifyTransaction

    @property
    def child_root_key(self) -> str:
        return "transactions"

    @property
    def child_conflict_column(self) -> str:
        return "shopify_transaction_id"

    def child_endpoint(self, shopify_order_id: int) -> str:
        return self.endpoints.transactions(shopify_order_id)

    def map_child_rows(self, records: Sequence[Any], *, order_id: int) -> list[dict[str, Any]]:
        dtos = [ShopifyTransactionDTO.model_validate(record) for record in records]
        return ShopifyTransactionMapper.to_rows(dtos, order_id=order_id)
