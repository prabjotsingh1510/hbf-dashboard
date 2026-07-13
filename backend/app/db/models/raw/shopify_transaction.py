"""Raw model: raw_shopify_transactions (immutable; INSERT/UPSERT by shopify_transaction_id only)."""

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


class RawShopifyTransaction(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify gateway transaction (sale/refund/void/authorization)."""

    __tablename__ = "raw_shopify_transactions"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify transactions; UPSERT by shopify_transaction_id."},
    )

    shopify_transaction_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw.raw_shopify_orders.id", ondelete="RESTRICT"), index=True
    )
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)  # sale/refund/void/authorization
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    gateway: Mapped[str | None] = mapped_column(String(64), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    order: Mapped[RawShopifyOrder] = relationship(back_populates="transactions")

    def __repr__(self) -> str:
        return f"<RawShopifyTransaction id={self.id} shopify_transaction_id={self.shopify_transaction_id}>"
