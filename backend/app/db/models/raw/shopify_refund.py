"""Raw model: raw_shopify_refunds (immutable; INSERT/UPSERT by shopify_refund_id only)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.raw.shopify_order import RawShopifyOrder


class RawShopifyRefund(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify refund event, linked to its owning raw order."""

    __tablename__ = "raw_shopify_refunds"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify refunds; UPSERT by shopify_refund_id."},
    )

    shopify_refund_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw.raw_shopify_orders.id", ondelete="RESTRICT"), index=True
    )
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    order: Mapped[RawShopifyOrder] = relationship(back_populates="refunds")

    def __repr__(self) -> str:
        return f"<RawShopifyRefund id={self.id} shopify_refund_id={self.shopify_refund_id}>"
