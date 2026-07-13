"""Raw model: raw_firstcry (PLACEHOLDER for the future FirstCry connector)."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin
from app.db.models.raw._passthrough import RawPassthroughMixin


class RawFirstcry(Base, IntegerPrimaryKeyMixin, TimestampMixin, RawPassthroughMixin):
    """PLACEHOLDER landing table for FirstCry data (specialized in a later milestone)."""

    __tablename__ = "raw_firstcry"
    __table_args__ = (
        UniqueConstraint("entity_type", "external_id", name="uq_raw_firstcry_entity_external"),
        {"schema": SCHEMA_RAW, "comment": "PLACEHOLDER: immutable raw FirstCry passthrough."},
    )

    def __repr__(self) -> str:
        return f"<RawFirstcry id={self.id} entity_type={self.entity_type!r} external_id={self.external_id!r}>"
