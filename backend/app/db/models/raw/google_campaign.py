"""Raw model: raw_google_campaigns (immutable; INSERT/UPSERT by google_campaign_id only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.raw.google_insight_daily import RawGoogleInsightDaily


class RawGoogleCampaign(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Google Ads campaign metadata (``status`` kept verbatim; normalized later)."""

    __tablename__ = "raw_google_campaigns"
    __table_args__ = (
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Google campaign metadata; UPSERT by google_campaign_id."},
    )

    google_campaign_id: Mapped[str] = mapped_column(String(64), unique=True)
    customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)  # Google account id
    name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    channel_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[str | None] = mapped_column(String(64), nullable=True)  # verbatim platform status
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    insights: Mapped[list[RawGoogleInsightDaily]] = relationship(back_populates="campaign")

    def __repr__(self) -> str:
        return f"<RawGoogleCampaign id={self.id} google_campaign_id={self.google_campaign_id!r}>"
