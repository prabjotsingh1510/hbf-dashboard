"""Reusable PostgreSQL UPSERT framework (``INSERT ... ON CONFLICT``).

A connector describes *how* rows conflict (an :class:`UpsertSpec`) and this module builds the correct
``INSERT ... ON CONFLICT`` statement. It supports single or composite conflict targets, targeting a
named constraint, DO NOTHING vs DO UPDATE, and only updating the columns actually supplied (so a
partial payload never nulls out existing data). Batching is handled by the repository.
"""

from __future__ import annotations

import enum
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import FromClause, func
from sqlalchemy.dialects.postgresql import Insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import DeclarativeBase

from app.exceptions import RepositoryException

# Columns never overwritten by an UPSERT's update clause.
_NEVER_UPDATE = frozenset({"id", "created_at"})


class ConflictAction(enum.Enum):
    """What to do when an inserted row conflicts with an existing one."""

    DO_NOTHING = "do_nothing"
    DO_UPDATE = "do_update"


@dataclass(frozen=True)
class UpsertSpec:
    """Describes how to resolve INSERT conflicts for a bulk upsert.

    Provide exactly one conflict target: either ``conflict_columns`` (e.g. an external id, or a
    composite business key) or a ``constraint`` name. ``update_columns`` defaults to "every supplied
    column except the primary key, ``created_at``, and the conflict columns"; ``updated_at`` is
    refreshed automatically unless ``set_updated_at`` is disabled.
    """

    conflict_columns: tuple[str, ...] = ()
    constraint: str | None = None
    action: ConflictAction = ConflictAction.DO_UPDATE
    update_columns: tuple[str, ...] | None = None
    set_updated_at: bool = True

    def __post_init__(self) -> None:
        if bool(self.conflict_columns) == bool(self.constraint):
            raise RepositoryException(
                "UpsertSpec requires exactly one of 'conflict_columns' or 'constraint'."
            )


def _resolve_update_columns(
    table: FromClause, spec: UpsertSpec, rows: Sequence[Mapping[str, Any]]
) -> list[str]:
    """Determine which columns the DO UPDATE clause should set."""
    if spec.update_columns is not None:
        return list(spec.update_columns)
    supplied: set[str] = set()
    for row in rows:
        supplied.update(row.keys())
    excluded = _NEVER_UPDATE | set(spec.conflict_columns)
    return [c.name for c in table.columns if c.name in supplied and c.name not in excluded]


def build_upsert_statement(
    model: type[DeclarativeBase],
    rows: Sequence[Mapping[str, Any]],
    spec: UpsertSpec,
) -> Insert:
    """Build an ``INSERT ... ON CONFLICT`` statement for ``rows`` against ``model``'s table."""
    if not rows:
        raise RepositoryException("build_upsert_statement requires at least one row.")

    table = model.__table__
    stmt = pg_insert(model).values([dict(r) for r in rows])

    if spec.action is ConflictAction.DO_NOTHING:
        return _apply_target(stmt, spec, do_nothing=True, set_=None)

    set_: dict[str, Any] = {col: stmt.excluded[col] for col in _resolve_update_columns(table, spec, rows)}
    if spec.set_updated_at and "updated_at" in table.columns:
        set_["updated_at"] = func.now()

    # Nothing to update (e.g. only key columns supplied) -> fall back to DO NOTHING (valid SQL).
    if not set_:
        return _apply_target(stmt, spec, do_nothing=True, set_=None)

    return _apply_target(stmt, spec, do_nothing=False, set_=set_)


def _apply_target(
    stmt: Insert, spec: UpsertSpec, *, do_nothing: bool, set_: dict[str, Any] | None
) -> Insert:
    """Attach the conflict target (constraint name or index columns) and action to ``stmt``."""
    if do_nothing:
        if spec.constraint is not None:
            return stmt.on_conflict_do_nothing(constraint=spec.constraint)
        return stmt.on_conflict_do_nothing(index_elements=list(spec.conflict_columns))
    assert set_ is not None  # guaranteed by caller
    if spec.constraint is not None:
        return stmt.on_conflict_do_update(constraint=spec.constraint, set_=set_)
    return stmt.on_conflict_do_update(index_elements=list(spec.conflict_columns), set_=set_)
