"""Raw model: raw_google_insights_daily (immutable daily campaign performance)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_RAW
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.raw.google_campaign import RawGoogleCampaign


class RawGoogleInsightDaily(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Google Ads daily campaign insight. One row per (campaign, day)."""

    __tablename__ = "raw_google_insights_daily"
    __table_args__ = (
        UniqueConstraint("campaign_id", "stat_date", name="uq_raw_google_insights_campaign_date"),
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Google daily insights; UPSERT by (campaign, date)."},
    )

    campaign_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw.raw_google_campaigns.id", ondelete="RESTRICT"), index=True
    )
    google_campaign_id: Mapped[str] = mapped_column(String(64), index=True)
    stat_date: Mapped[date] = mapped_column(Date, index=True)
    spend: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    impressions: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    clicks: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    conversions: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    conversions_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    campaign: Mapped[RawGoogleCampaign] = relationship(back_populates="insights")

    def __repr__(self) -> str:
        return f"<RawGoogleInsightDaily id={self.id} campaign_id={self.campaign_id} stat_date={self.stat_date}>"
