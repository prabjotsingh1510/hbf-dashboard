"""Reference model: campaign_mapping (many platform campaigns -> one business campaign)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.enums import AdPlatform, ad_platform_enum
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_marketing import FactMarketing


class CampaignMapping(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """Groups many platform campaigns under one internal business campaign.

    ``(platform, external_campaign_id)`` is unique — each platform campaign belongs to exactly one
    business campaign. There is intentionally no FK to the raw campaign tables: raw is keyed by
    external id and is an immutable landing zone, so the link is by external id, not a hard FK.
    """

    __tablename__ = "campaign_mapping"
    __table_args__ = (
        UniqueConstraint(
            "platform", "external_campaign_id", name="uq_campaign_mapping_platform_external"
        ),
        {"schema": SCHEMA_REF, "comment": "Many platform campaigns -> one internal business campaign."},
    )

    platform: Mapped[AdPlatform] = mapped_column(ad_platform_enum, index=True)
    external_campaign_id: Mapped[str] = mapped_column(String(64), index=True)
    business_campaign_name: Mapped[str] = mapped_column(String(255), index=True)

    marketing_facts: Mapped[list[FactMarketing]] = relationship(
        back_populates="campaign_mapping"
    )

    def __repr__(self) -> str:
        return (
            f"<CampaignMapping id={self.id} platform={self.platform} "
            f"business_campaign_name={self.business_campaign_name!r}>"
        )
