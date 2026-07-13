"""Raw model: raw_shopify_customers (immutable; INSERT/UPSERT by shopify_customer_id only)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin


class RawShopifyCustomer(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify customer.

    ``orders_count`` / ``total_spent`` are the platform's own reported figures, stored here only for
    fidelity. They are explicitly NOT trusted downstream — analytics recomputes customer metrics from
    ``fact_orders``.
    """

    __tablename__ = "raw_shopify_customers"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify customers; UPSERT by shopify_customer_id."},
    )

    shopify_customer_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    accepts_marketing: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    orders_count: Mapped[int | None] = mapped_column(Integer, nullable=True)  # platform-reported, untrusted
    total_spent: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)  # untrusted
    platform_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    def __repr__(self) -> str:
        return f"<RawShopifyCustomer id={self.id} shopify_customer_id={self.shopify_customer_id}>"
