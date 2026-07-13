"""Analytics model: fact_marketing (cleaned, campaign x day spend facts)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_ANALYTICS
from app.db.base import Base
from app.db.enums import AdPlatform, ad_platform_enum
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.reference.campaign_mapping import CampaignMapping
    from app.db.models.reference.currency import Currency


class FactMarketing(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Cleaned marketing spend/performance at campaign x day grain.

    Stores raw performance *facts* (spend, impressions, clicks, reach) — not KPIs. ROAS, CPC, CPM,
    and CTR are ratios computed on demand from these. ``conversions_reported`` is the platform's own
    conversion count, kept for diagnostics only; it is NEVER treated as revenue (revenue comes solely
    from Shopify orders).
    """

    __tablename__ = "fact_marketing"
    __table_args__ = (
        UniqueConstraint(
            "platform",
            "external_campaign_id",
            "stat_date",
            name="uq_fact_marketing_platform_campaign_date",
        ),
        CheckConstraint("spend >= 0", name="spend_non_negative"),
        CheckConstraint("impressions >= 0", name="impressions_non_negative"),
        CheckConstraint("clicks >= 0", name="clicks_non_negative"),
        {"schema": SCHEMA_ANALYTICS, "comment": "Cleaned campaign x day spend facts (no KPIs)."},
    )

    platform: Mapped[AdPlatform] = mapped_column(ad_platform_enum, index=True)
    campaign_mapping_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ref.campaign_mapping.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    currency_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ref.currency.id", ondelete="RESTRICT"), index=True
    )
    external_campaign_id: Mapped[str] = mapped_column(String(64), index=True)
    stat_date: Mapped[date] = mapped_column(Date, index=True)

    spend: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    impressions: Mapped[int] = mapped_column(BigInteger, server_default="0")
    clicks: Mapped[int] = mapped_column(BigInteger, server_default="0")
    reach: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    conversions_reported: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    campaign_mapping: Mapped[CampaignMapping | None] = relationship(
        back_populates="marketing_facts"
    )
    currency: Mapped[Currency] = relationship()

    def __repr__(self) -> str:
        return (
            f"<FactMarketing id={self.id} platform={self.platform} "
            f"external_campaign_id={self.external_campaign_id!r} stat_date={self.stat_date}>"
        )
