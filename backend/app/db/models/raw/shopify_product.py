"""Raw model: raw_shopify_products (immutable; INSERT/UPSERT by shopify_product_id only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin


class RawShopifyProduct(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify product (immutable; UPSERT by shopify_product_id)."""

    __tablename__ = "raw_shopify_products"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify products; UPSERT by shopify_product_id."},
    )

    shopify_product_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    product_type: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vendor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    def __repr__(self) -> str:
        return f"<RawShopifyProduct id={self.id} shopify_product_id={self.shopify_product_id}>"
