"""Durable ingestion checkpoints backed by ``system.source_sync_state``.

A streaming job saves its pagination position after every committed page so an interrupted sync can
resume where it stopped instead of re-reading the whole source. Two pieces of state, with different
lifetimes:

* ``cursor`` — the *in-flight* resume point. Written per page, cleared by :meth:`CheckpointStore.complete`.
* ``watermark`` — the high-water mark of a *completed* sync, used to scope the next fresh run.

This is deliberately connector-agnostic (it only knows a ``source``/``entity`` pair) so the Meta and
Google connectors can reuse it without inheriting anything Shopify-specific.

All access goes through the repository layer — no module here touches a SQLAlchemy model directly
(ADR-006). Reads and writes flush but never commit: the caller's :class:`TransactionManager` owns the
commit, which is what makes "the checkpoint advances only if the page's data committed" true.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.db.models.system.source_sync_state import SourceSyncState
from app.repositories.generic import GenericRepository


@dataclass(frozen=True)
class Checkpoint:
    """A point-in-time snapshot of one entity's sync progress."""

    cursor: str | None = None
    watermark: datetime | None = None
    pages_completed: int = 0
    records_completed: int = 0

    @property
    def is_resumable(self) -> bool:
        """Whether an interrupted sync left a cursor to resume from."""
        return self.cursor is not None


class CheckpointStore:
    """Loads and stores :class:`Checkpoint` state for a ``(source, entity)`` pair."""

    def __init__(self, session: Session) -> None:
        self._repo = GenericRepository(session, SourceSyncState)

    def load(self, source: str, entity: str) -> Checkpoint:
        """Return the stored checkpoint, or an empty one if this entity has never synced."""
        row = self._row(source, entity)
        if row is None:
            return Checkpoint()
        return Checkpoint(
            cursor=row.cursor,
            watermark=row.watermark,
            pages_completed=row.pages_completed,
            records_completed=row.records_completed,
        )

    def save(
        self,
        source: str,
        entity: str,
        *,
        cursor: str | None,
        pages_completed: int,
        records_completed: int,
        etl_run_id: int | None = None,
    ) -> None:
        """Record an in-flight resume point after a page has been processed.

        Call this inside the same transaction as the page's data write so the two commit together.
        """
        self._write(
            source,
            entity,
            {
                "cursor": cursor,
                "pages_completed": pages_completed,
                "records_completed": records_completed,
                "last_etl_run_id": etl_run_id,
            },
        )

    def complete(
        self,
        source: str,
        entity: str,
        *,
        watermark: datetime | None = None,
        etl_run_id: int | None = None,
    ) -> None:
        """Mark a sync finished: clear the resume cursor and advance the watermark.

        A cleared cursor is what tells the next run to start fresh rather than resume.
        """
        values: dict[str, object] = {
            "cursor": None,
            "last_success_at": datetime.now(UTC),
            "last_etl_run_id": etl_run_id,
        }
        if watermark is not None:
            values["watermark"] = watermark
        self._write(source, entity, values)

    def _row(self, source: str, entity: str) -> SourceSyncState | None:
        found = self._repo.filter(source=source, entity=entity, limit=1)
        return found[0] if found else None

    def _write(self, source: str, entity: str, values: dict[str, object]) -> None:
        row = self._row(source, entity)
        if row is None:
            self._repo.create({"source": source, "entity": entity, **values})
        else:
            self._repo.update(row, values)
