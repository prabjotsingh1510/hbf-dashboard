"""Raw model: raw_manual_shopflo (PLACEHOLDER for manual Shopflo exports)."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin
from app.db.models.raw._passthrough import RawPassthroughMixin


class RawManualShopflo(Base, IntegerPrimaryKeyMixin, TimestampMixin, RawPassthroughMixin):
    """PLACEHOLDER landing table for manual Shopflo exports (checkout/COD/RTO)."""

    __tablename__ = "raw_manual_shopflo"
    __table_args__ = (
        UniqueConstraint("entity_type", "external_id", name="uq_raw_manual_shopflo_entity_external"),
        {"schema": SCHEMA_RAW, "comment": "PLACEHOLDER: immutable raw Shopflo manual-export passthrough."},
    )

    def __repr__(self) -> str:
        return f"<RawManualShopflo id={self.id} entity_type={self.entity_type!r} external_id={self.external_id!r}>"
