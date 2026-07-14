"""Placeholder DTOs for future marketplaces (Amazon, Blinkit, FirstCry).

These mirror the raw passthrough tables: an optional entity type + external id + verbatim payload.
They are intentionally minimal and are specialized when each source's connector is built.
"""

from __future__ import annotations

from typing import Any

from app.dto.base import BaseDTO


class _PassthroughDTO(BaseDTO):
    """Shared shape for placeholder marketplace DTOs (entity type + external id + payload)."""

    entity_type: str | None = None
    external_id: str | None = None
    raw_payload: dict[str, Any] | None = None


class AmazonPlaceholderDTO(_PassthroughDTO):
    """Placeholder DTO for Amazon SP-API data (finalized in the Amazon connector milestone)."""


class BlinkitPlaceholderDTO(_PassthroughDTO):
    """Placeholder DTO for Blinkit data (finalized in the Blinkit connector milestone)."""


class FirstCryPlaceholderDTO(_PassthroughDTO):
    """Placeholder DTO for FirstCry data (finalized in the FirstCry connector milestone)."""
