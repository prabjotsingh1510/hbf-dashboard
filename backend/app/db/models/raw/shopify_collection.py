"""Raw model: raw_shopify_collections (immutable; INSERT/UPSERT by shopify_collection_id only)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin


class RawShopifyCollection(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify collection (immutable; UPSERT by shopify_collection_id)."""

    __tablename__ = "raw_shopify_collections"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify collections; UPSERT by shopify_collection_id."},
    )

    shopify_collection_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    handle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    collection_type: Mapped[str | None] = mapped_column(String(32), nullable=True)  # custom/smart
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    def __repr__(self) -> str:
        return f"<RawShopifyCollection id={self.id} shopify_collection_id={self.shopify_collection_id}>"
