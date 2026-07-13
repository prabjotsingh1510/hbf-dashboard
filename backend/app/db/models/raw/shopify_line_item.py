"""Raw model: raw_shopify_line_items (immutable; INSERT/UPSERT by shopify_line_item_id only)."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.raw.shopify_order import RawShopifyOrder


class RawShopifyLineItem(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify order line item.

    ``order_id`` is an internal FK to the owning raw order (line items always arrive embedded in the
    order payload). Product/variant links are kept as external ids only; the internal product link is
    resolved later in the analytics layer.
    """

    __tablename__ = "raw_shopify_line_items"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify line items; UPSERT by shopify_line_item_id."},
    )

    shopify_line_item_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw.raw_shopify_orders.id", ondelete="RESTRICT"), index=True
    )
    shopify_product_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    shopify_variant_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    sku: Mapped[str | None] = mapped_column(String(128), nullable=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    total_discount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    order: Mapped[RawShopifyOrder] = relationship(back_populates="line_items")

    def __repr__(self) -> str:
        return f"<RawShopifyLineItem id={self.id} shopify_line_item_id={self.shopify_line_item_id}>"
