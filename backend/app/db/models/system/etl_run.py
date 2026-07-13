"""System model: etl_runs (one row per ingestion/transform run)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_SYSTEM
from app.db.base import Base
from app.db.enums import SyncStatus, sync_status_enum
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.system.api_sync_log import ApiSyncLog


class EtlRun(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """A single ingestion or transform run and its outcome."""

    __tablename__ = "etl_runs"
    __table_args__ = (
        {"schema": SCHEMA_SYSTEM, "comment": "One row per ingestion/transform run."},
    )

    source: Mapped[str] = mapped_column(String(64), index=True)  # e.g. 'shopify', 'meta'
    run_type: Mapped[str | None] = mapped_column(String(64), nullable=True)  # e.g. 'orders'
    status: Mapped[SyncStatus] = mapped_column(sync_status_enum, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rows_read: Mapped[int] = mapped_column(Integer, server_default="0")
    rows_written: Mapped[int] = mapped_column(Integer, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    logs: Mapped[list[ApiSyncLog]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<EtlRun id={self.id} source={self.source!r} status={self.status}>"
