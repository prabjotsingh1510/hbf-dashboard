"""Raw model: raw_meta_insights_daily (immutable daily campaign performance)."""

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
    from app.db.models.raw.meta_campaign import RawMetaCampaign


class RawMetaInsightDaily(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Verbatim Meta daily campaign insight (``time_increment=1`` grain).

    ``actions`` keeps the platform's ``actions[]`` array verbatim (landing page views, add-to-cart,
    checkout, platform-reported purchases). One row per (campaign, day).
    """

    __tablename__ = "raw_meta_insights_daily"
    __table_args__ = (
        UniqueConstraint("campaign_id", "stat_date", name="uq_raw_meta_insights_campaign_date"),
        {"schema": SCHEMA_RAW, "comment": "Immutable raw Meta daily insights; UPSERT by (campaign, date)."},
    )

    campaign_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw.raw_meta_campaigns.id", ondelete="RESTRICT"), index=True
    )
    meta_campaign_id: Mapped[str] = mapped_column(String(64), index=True)
    stat_date: Mapped[date] = mapped_column(Date, index=True)
    spend: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    impressions: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    clicks: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    reach: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    actions: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB, nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    campaign: Mapped[RawMetaCampaign] = relationship(back_populates="insights")

    def __repr__(self) -> str:
        return f"<RawMetaInsightDaily id={self.id} campaign_id={self.campaign_id} stat_date={self.stat_date}>"
