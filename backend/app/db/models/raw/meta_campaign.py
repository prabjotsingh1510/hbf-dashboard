"""Raw model: raw_meta_campaigns (immutable; INSERT/UPSERT by meta_campaign_id only)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.raw.meta_insight_daily import RawMetaInsightDaily


class RawMetaCampaign(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Meta campaign metadata.

    ``status`` is stored as the platform's verbatim string (raw fidelity); normalization to
    :class:`~app.db.enums.CampaignStatus` happens later in the business-logic layer.
    """

    __tablename__ = "raw_meta_campaigns"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Meta campaign metadata; UPSERT by meta_campaign_id."},
    )

    meta_campaign_id: Mapped[str] = mapped_column(String(64), unique=True)
    account_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    objective: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str | None] = mapped_column(String(64), nullable=True)  # verbatim platform status
    platform_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    platform_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    insights: Mapped[list[RawMetaInsightDaily]] = relationship(back_populates="campaign")

    def __repr__(self) -> str:
        return f"<RawMetaCampaign id={self.id} meta_campaign_id={self.meta_campaign_id!r}>"
