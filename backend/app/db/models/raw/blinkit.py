"""Raw model: raw_blinkit (PLACEHOLDER for the future Blinkit connector)."""

from __future__ import annotations

from sqlalchemy import UniqueConstraint

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin
from app.db.models.raw._passthrough import RawPassthroughMixin


class RawBlinkit(Base, IntegerPrimaryKeyMixin, TimestampMixin, RawPassthroughMixin):
    """PLACEHOLDER landing table for Blinkit data (specialized in a later milestone)."""

    __tablename__ = "raw_blinkit"
    __table_args__ = (
        UniqueConstraint("entity_type", "external_id", name="uq_raw_blinkit_entity_external"),
        {"schema": SCHEMA_RAW, "comment": "PLACEHOLDER: immutable raw Blinkit passthrough."},
    )

    def __repr__(self) -> str:
        return f"<RawBlinkit id={self.id} entity_type={self.entity_type!r} external_id={self.external_id!r}>"
