"""System model: api_sync_logs (per-API-call log under an ETL run)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_SYSTEM
from app.db.base import Base
from app.db.enums import SyncStatus, sync_status_enum
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.system.etl_run import EtlRun


class ApiSyncLog(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """A single external API call made during an ETL run.

    ``ON DELETE CASCADE`` on the run FK: these logs are wholly owned by their run, so pruning a run
    prunes its logs (these operational tables are safe to prune, unlike raw/analytics data).
    """

    __tablename__ = "api_sync_logs"
    __table_args__ = (
        {"schema": SCHEMA_SYSTEM, "comment": "Per-API-call log lines belonging to an ETL run."},
    )

    etl_run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("system.etl_runs.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(64))
    endpoint: Mapped[str | None] = mapped_column(String(512), nullable=True)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[SyncStatus] = mapped_column(sync_status_enum)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)

    run: Mapped[EtlRun] = relationship(back_populates="logs")

    def __repr__(self) -> str:
        return f"<ApiSyncLog id={self.id} etl_run_id={self.etl_run_id} status={self.status}>"
