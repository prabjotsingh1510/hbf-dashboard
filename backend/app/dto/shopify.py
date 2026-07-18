"""Production Shopify DTOs.

These map directly to the structure returned by the Shopify Admin API for orders, line items,
refunds, transactions, and customers. They extract the fields the ``raw_shopify_*`` tables carry and
preserve the full payload for replay (ADR-003).

Validation happens here and nowhere else (ADR-005): the rest of the pipeline works with typed
objects, and ``extra="ignore"`` (from :class:`~app.dto.base.BaseDTO`) absorbs new Shopify fields
without breaking ingestion.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import AliasPath, ConfigDict, Field, model_validator

from app.dto.base import BaseDTO


class ShopifyPayloadDTO(BaseDTO):
    """Base for Shopify DTOs: captures the verbatim payload and tolerates Shopify's loose types.

    * ``raw_payload`` is filled automatically from the incoming dict, so every entity — including the
      ones nested inside an order — reaches its raw table with the exact bytes Shopify sent. Without
      this, nested payloads would persist as ``{}`` and ADR-003's "replayable copy of every source
      payload" would only hold for top-level records.
    * ``coerce_numbers_to_str`` because Shopify sends some string-typed columns as JSON numbers
      (``order_number`` is an int), which Pydantic v2 does not coerce to ``str`` by default.
    """

    model_config = ConfigDict(coerce_numbers_to_str=True)

    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _capture_raw_payload(cls, data: Any) -> Any:
        """Stash the verbatim source dict on the DTO before field validation strips unknown keys."""
        if isinstance(data, dict) and "raw_payload" not in data:
            return {**data, "raw_payload": data}
        return data


class ShopifyCustomerDTO(ShopifyPayloadDTO):
    """DTO for a Shopify customer."""

    id: int
    email: str | None = None
    phone: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    accepts_marketing: bool | None = None
    orders_count: int | None = None
    total_spent: Decimal | None = None
    created_at: datetime | None = None


class ShopifyLineItemDTO(ShopifyPayloadDTO):
    """DTO for a Shopify line item."""

    id: int
    product_id: int | None = None
    variant_id: int | None = None
    title: str | None = None
    sku: str | None = None
    quantity: int | None = None
    price: Decimal | None = None
    total_discount: Decimal | None = None


class ShopifyRefundDTO(ShopifyPayloadDTO):
    """DTO for a Shopify refund.

    Shopify's refund payload carries no top-level amount — the refunded value is the sum of the
    refund's own transactions — and puts the human reason under ``note``. Both are normalized here so
    the raw column matches what Shopify itself reports; the verbatim payload is still kept for replay.
    """

    id: int
    amount: Decimal | None = None
    reason: str | None = Field(default=None, validation_alias=AliasPath("note"))
    processed_at: datetime | None = None

    @model_validator(mode="after")
    def _sum_transaction_amounts(self) -> Self:
        """Derive ``amount`` by summing the refund's transactions when Shopify omits a total.

        Deliberately an *after* validator reading the captured payload: deriving it in a ``before``
        validator would inject the computed field into ``raw_payload`` and stop it being verbatim.
        """
        if self.amount is not None:
            return self
        transactions = self.raw_payload.get("transactions")
        if not isinstance(transactions, list):
            return self
        amounts = [
            Decimal(str(item["amount"]))
            for item in transactions
            if isinstance(item, dict) and item.get("amount") is not None
        ]
        if amounts:
            self.amount = sum(amounts, Decimal(0))
        return self


class ShopifyTransactionDTO(ShopifyPayloadDTO):
    """DTO for a Shopify transaction."""

    id: int
    kind: str | None = None
    status: str | None = None
    amount: Decimal | None = None
    gateway: str | None = None
    processed_at: datetime | None = None


class ShopifyOrderDTO(ShopifyPayloadDTO):
    """DTO for a Shopify order, with the entities Shopify nests inside the order payload."""

    id: int
    order_number: str | None = None
    email: str | None = None
    financial_status: str | None = None
    fulfillment_status: str | None = None
    cancel_reason: str | None = None
    currency: str | None = None
    total_price: Decimal | None = None
    subtotal_price: Decimal | None = None
    total_discounts: Decimal | None = None
    total_tax: Decimal | None = None
    # Shopify reports shipping only inside a price set, and omits the key entirely on some orders.
    total_shipping: Decimal | None = Field(
        default=None,
        validation_alias=AliasPath("total_shipping_price_set", "shop_money", "amount"),
    )
    tags: str | None = None
    processed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    customer: ShopifyCustomerDTO | None = None
    line_items: list[ShopifyLineItemDTO] = Field(default_factory=list)
    refunds: list[ShopifyRefundDTO] = Field(default_factory=list)
    transactions: list[ShopifyTransactionDTO] = Field(default_factory=list)


class ShopifyProductDTO(ShopifyPayloadDTO):
    """DTO for a Shopify product.

    ``variants`` are kept only inside ``raw_payload`` — there is no variant table in the current
    schema (``raw_shopify_product_variants`` is deferred, ADR-018), and the payload is verbatim, so
    nothing is lost. ``variants[].inventory_item_id`` is what later links a product to its inventory
    levels; resolving that link belongs to the transform layer, not to raw ingestion.
    """

    id: int
    title: str | None = None
    handle: str | None = None
    product_type: str | None = None
    vendor: str | None = None
    status: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ShopifyCollectionDTO(ShopifyPayloadDTO):
    """DTO for a Shopify collection (custom or smart — both share this shape).

    ``collection_type`` is not a payload field: which flavour a collection is comes from *which
    endpoint served it*, so the job tells the mapper rather than the DTO guessing.
    """

    id: int
    title: str | None = None
    handle: str | None = None
    updated_at: datetime | None = None


class ShopifyInventoryLevelDTO(ShopifyPayloadDTO):
    """DTO for a Shopify inventory level (one item's stock at one location).

    Shopify reports inventory against an ``inventory_item_id``, never a variant id — the variant link
    lives on the product payload, so ``shopify_variant_id`` is resolved later, not here.
    """

    inventory_item_id: int
    location_id: int
    available: int | None = None
    updated_at: datetime | None = None
