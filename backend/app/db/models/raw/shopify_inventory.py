"""Raw model: raw_shopify_inventory_levels (immutable inventory snapshots)."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import BigInteger, Date, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin


class RawShopifyInventoryLevel(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Shopify inventory level, captured per item/location/day.

    A snapshot table (not a stream): one row per (inventory item, location, snapshot date). Because
    the source is mutable, capturing daily snapshots preserves history.
    """

    __tablename__ = "raw_shopify_inventory_levels"
    __table_args__ = (
        UniqueConstraint(
            "shopify_inventory_item_id",
            "location_id",
            "snapshot_date",
            name="uq_raw_shopify_inventory_item_location_date",
        ),
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Shopify inventory snapshots (item x location x day)."},
    )

    shopify_inventory_item_id: Mapped[int] = mapped_column(BigInteger, index=True)
    location_id: Mapped[int] = mapped_column(BigInteger, index=True)
    snapshot_date: Mapped[date] = mapped_column(Date, index=True)
    shopify_variant_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    available: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<RawShopifyInventoryLevel id={self.id} "
            f"item={self.shopify_inventory_item_id} date={self.snapshot_date}>"
        )
