"""Shared columns for raw *passthrough placeholder* tables (future / manual sources).

These sources (Amazon, Blinkit, FirstCry, Shopflo, BIK) do not have a finalized schema yet. Their
placeholder tables land data near-verbatim now so future connector milestones can start INSERTing
immediately; the structured columns are specialized when each source's real payload is known.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column


class RawPassthroughMixin:
    """External identity + verbatim payload columns shared by placeholder raw tables."""

    entity_type: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    source_batch: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
