"""System model: source_sync_state (per-source/entity incremental ingestion watermark).

The durable home for a connector's resume point, as sketched in ``ARCHITECTURE.md §3.4`` and deferred
by ADR-018. One row per ``(source, entity)`` pair — the same identity ``etl_runs`` records as
``(source, run_type)``.

Two independent pieces of state live here:

* ``cursor`` — an *in-flight* pagination position. Non-null means the last sync was interrupted part
  way through and should resume from it. Cleared on successful completion.
* ``watermark`` — the high-water mark of a *completed* sync (e.g. the newest ``updated_at`` seen), so
  the next fresh run only asks the source for what changed since.

Like the rest of the ``system`` schema this is operational state, not the immutable raw layer, so
updating a row in place is expected (ADR-003 constrains ``raw.*``, not ``system.*``).
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_SYSTEM
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin


class SourceSyncState(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """The resume point and watermark for one source's entity sync."""

    __tablename__ = "source_sync_state"
    __table_args__ = (
        UniqueConstraint("source", "entity"),  # named by the metadata convention (ADR-017)
        {
            "schema": SCHEMA_SYSTEM,
            "comment": "Per-source/entity ingestion watermark and resume cursor.",
        },
    )

    source: Mapped[str] = mapped_column(String(64), index=True)  # e.g. 'shopify'
    entity: Mapped[str] = mapped_column(String(64))  # e.g. 'orders'
    #: Absolute next-page URL of an interrupted sync; NULL when no sync is in flight.
    cursor: Mapped[str | None] = mapped_column(Text, nullable=True)
    #: High-water mark of the last completed sync, for incremental pulls.
    watermark: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: Progress of the in-flight sync, reset when a run completes.
    pages_completed: Mapped[int] = mapped_column(Integer, server_default="0")
    records_completed: Mapped[int] = mapped_column(Integer, server_default="0")
    #: The etl_runs row that last wrote this state (no FK: history may be pruned independently).
    last_etl_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    @property
    def is_resumable(self) -> bool:
        """Whether an interrupted sync left a cursor to resume from."""
        return self.cursor is not None

    def __repr__(self) -> str:
        return (
            f"<SourceSyncState id={self.id} source={self.source!r} "
            f"entity={self.entity!r} resumable={self.is_resumable}>"
        )
