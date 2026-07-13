"""System model: report_history (one row per generated report)."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_SYSTEM
from app.db.base import Base
from app.db.enums import SyncStatus, sync_status_enum
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin


class ReportHistory(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """A generated report run (e.g. the weekly executive report).

    Reuses :class:`SyncStatus` for the generation outcome — the pending/running/success/failed
    lifecycle is identical to an ETL run's, so a separate enum would be duplication.
    """

    __tablename__ = "report_history"
    __table_args__ = (
        {"schema": SCHEMA_SYSTEM, "comment": "One row per generated report run."},
    )

    report_type: Mapped[str] = mapped_column(String(64), index=True)  # e.g. 'weekly_executive'
    status: Mapped[SyncStatus] = mapped_column(sync_status_enum, index=True)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    output_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:
        return f"<ReportHistory id={self.id} report_type={self.report_type!r} status={self.status}>"
