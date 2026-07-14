"""Placeholder Google Ads DTOs (finalized in the Google connector milestone). No API logic here."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.dto.base import BaseDTO


class GoogleCampaignDTO(BaseDTO):
    """Placeholder DTO for Google Ads campaign metadata."""

    google_campaign_id: str
    customer_id: str | None = None
    name: str | None = None
    channel_type: str | None = None
    status: str | None = None
    raw_payload: dict[str, Any] | None = None


class GoogleInsightDTO(BaseDTO):
    """Placeholder DTO for a Google Ads daily campaign insight."""

    google_campaign_id: str
    stat_date: date
    spend: Decimal | None = None
    impressions: int | None = None
    clicks: int | None = None
    conversions: Decimal | None = None
    conversions_value: Decimal | None = None
    raw_payload: dict[str, Any] | None = None
