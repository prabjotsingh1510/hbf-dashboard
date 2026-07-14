"""Placeholder Meta Ads DTOs (finalized in the Meta connector milestone). No API logic here."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.dto.base import BaseDTO


class MetaCampaignDTO(BaseDTO):
    """Placeholder DTO for Meta campaign metadata."""

    meta_campaign_id: str
    account_id: str | None = None
    name: str | None = None
    objective: str | None = None
    status: str | None = None
    raw_payload: dict[str, Any] | None = None


class MetaInsightDTO(BaseDTO):
    """Placeholder DTO for a Meta daily campaign insight (``time_increment=1`` grain)."""

    meta_campaign_id: str
    stat_date: date
    spend: Decimal | None = None
    impressions: int | None = None
    clicks: int | None = None
    reach: int | None = None
    actions: list[dict[str, Any]] | None = None
    raw_payload: dict[str, Any] | None = None
