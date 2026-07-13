"""Raw model: raw_shopify_orders.

Immutable landing table. Ingestion INSERTs or UPSERTs by ``shopify_order_id`` only; it never
UPDATEs or DELETEs historical business data. ``source_payload`` keeps the full verbatim API payload
so any field can be re-derived later without re-fetching.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, DateTime, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.raw.shopify_line_item import RawShopifyLineItem
    from app.db.models.raw.shopify_refund import RawShopifyRefund
    from app.db.models.raw.shopify_transaction import RawShopifyTransaction


class RawShopifyOrder(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify order header (immutable; INSERT/UPSERT by shopify_order_id only)."""

    __tablename__ = "raw_shopify_orders"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify orders; UPSERT by shopify_order_id."},
    )

    shopify_order_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    order_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    shopify_customer_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    financial_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fulfillment_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(64), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    total_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    subtotal_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total_discounts: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total_tax: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total_shipping: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    platform_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    platform_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    line_items: Mapped[list[RawShopifyLineItem]] = relationship(back_populates="order")
    refunds: Mapped[list[RawShopifyRefund]] = relationship(back_populates="order")
    transactions: Mapped[list[RawShopifyTransaction]] = relationship(back_populates="order")

    def __repr__(self) -> str:
        return f"<RawShopifyOrder id={self.id} shopify_order_id={self.shopify_order_id}>"
