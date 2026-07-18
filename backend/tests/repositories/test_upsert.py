"""Tests for the UPSERT framework.

Statement construction and spec validation are database-agnostic and always run. The execution test
uses ``INSERT ... ON CONFLICT`` and therefore only runs on PostgreSQL (set ``TEST_DATABASE_URL``).
"""

from __future__ import annotations

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.exceptions import RepositoryException
from app.repositories import ConflictAction, GenericRepository, UpsertSpec, build_upsert_statement
from tests.support import Widget


def _compiled(spec: UpsertSpec) -> str:
    rows = [{"external_id": "w-1", "name": "N", "value": 1}]
    stmt = build_upsert_statement(Widget, rows, spec)
    return str(stmt.compile(dialect=postgresql.dialect())).upper()


def test_spec_requires_exactly_one_conflict_target() -> None:
    with pytest.raises(RepositoryException):
        UpsertSpec()  # neither conflict_columns nor constraint
    with pytest.raises(RepositoryException):
        UpsertSpec(conflict_columns=("external_id",), constraint="uq_widget_external_id")


def test_do_update_statement_compiles() -> None:
    sql = _compiled(UpsertSpec(conflict_columns=("external_id",)))
    assert "ON CONFLICT" in sql
    assert "DO UPDATE" in sql


def test_do_nothing_statement_compiles() -> None:
    sql = _compiled(UpsertSpec(conflict_columns=("external_id",), action=ConflictAction.DO_NOTHING))
    assert "ON CONFLICT" in sql
    assert "DO NOTHING" in sql


def test_build_upsert_requires_rows() -> None:
    with pytest.raises(RepositoryException):
        build_upsert_statement(Widget, [], UpsertSpec(conflict_columns=("external_id",)))


def _skip_unless_postgres(db_session: Session) -> None:
    if db_session.bind is None or db_session.bind.dialect.name != "postgresql":
        pytest.skip("bulk_upsert execution requires PostgreSQL (set TEST_DATABASE_URL)")


def test_bulk_upsert_counts_pure_inserts(db_session: Session) -> None:
    """All-new rows: every row is written, so every row is counted.

    Regression: the count used to come from ``cursor.rowcount``, which SQLAlchemy leaves at ``-1`` for
    an INSERT that returns no rows — so this returned ``-1`` per batch and callers recorded negative
    writes. Nothing asserted the return value, so it went unnoticed from M4 until a live end-to-end run.
    """
    _skip_unless_postgres(db_session)
    repo: GenericRepository[Widget] = GenericRepository(db_session, Widget)
    spec = UpsertSpec(conflict_columns=("external_id",))

    assert repo.bulk_upsert([{"external_id": "i-1", "name": "A", "value": 1}], spec) == 1
    assert (
        repo.bulk_upsert(
            [{"external_id": "i-2", "name": "B", "value": 2}, {"external_id": "i-3", "name": "C", "value": 3}],
            spec,
        )
        == 2
    )
    assert repo.bulk_upsert([], spec) == 0


def test_bulk_upsert_counts_pure_updates(db_session: Session) -> None:
    """All rows conflict: DO UPDATE writes every one of them, so every one is counted."""
    _skip_unless_postgres(db_session)
    repo: GenericRepository[Widget] = GenericRepository(db_session, Widget)
    spec = UpsertSpec(conflict_columns=("external_id",))
    seed = [{"external_id": "u-1", "name": "A", "value": 1}, {"external_id": "u-2", "name": "B", "value": 2}]
    assert repo.bulk_upsert(seed, spec) == 2

    updated = repo.bulk_upsert(
        [{"external_id": "u-1", "name": "A2", "value": 10}, {"external_id": "u-2", "name": "B2", "value": 20}],
        spec,
    )
    assert updated == 2, "every conflicting row is rewritten by DO UPDATE and must be counted"

    db_session.flush()
    db_session.expire_all()
    assert repo.count() == 2, "updates must not duplicate rows"
    assert repo.get_by_external_id("u-1", column="external_id").value == 10  # type: ignore[union-attr]


def test_bulk_upsert_counts_mixed_insert_and_update_batches(db_session: Session) -> None:
    """A batch of some-new/some-conflicting rows counts both, and batching sums across batches."""
    _skip_unless_postgres(db_session)
    repo: GenericRepository[Widget] = GenericRepository(db_session, Widget)
    spec = UpsertSpec(conflict_columns=("external_id",))
    assert repo.bulk_upsert([{"external_id": "m-1", "name": "A", "value": 1}], spec) == 1

    # 1 existing (update) + 2 new (insert) = 3 written.
    mixed = repo.bulk_upsert(
        [
            {"external_id": "m-1", "name": "A2", "value": 9},
            {"external_id": "m-2", "name": "B", "value": 2},
            {"external_id": "m-3", "name": "C", "value": 3},
        ],
        spec,
    )
    assert mixed == 3

    # Split across batches: the total must sum, not report only the final batch.
    batched = repo.bulk_upsert(
        [{"external_id": f"m-{i}", "name": "N", "value": i} for i in range(1, 7)],
        spec,
        batch_size=2,
    )
    assert batched == 6, "must sum every batch (3 batches x 2 rows), not just the last"

    db_session.flush()
    db_session.expire_all()
    assert repo.count() == 6


def test_bulk_upsert_do_nothing_counts_only_real_inserts(db_session: Session) -> None:
    """DO NOTHING must not count a skipped conflict as a write."""
    _skip_unless_postgres(db_session)
    repo: GenericRepository[Widget] = GenericRepository(db_session, Widget)
    spec = UpsertSpec(conflict_columns=("external_id",), action=ConflictAction.DO_NOTHING)

    assert repo.bulk_upsert([{"external_id": "n-1", "name": "A", "value": 1}], spec) == 1
    # Same key again: nothing is written, so nothing is counted.
    assert repo.bulk_upsert([{"external_id": "n-1", "name": "B", "value": 2}], spec) == 0
    # One existing + one new -> only the new row counts.
    assert (
        repo.bulk_upsert(
            [{"external_id": "n-1", "name": "C", "value": 3}, {"external_id": "n-2", "name": "D", "value": 4}],
            spec,
        )
        == 1
    )
    db_session.flush()
    db_session.expire_all()
    assert repo.get_by_external_id("n-1", column="external_id").name == "A"  # type: ignore[union-attr]


def test_bulk_upsert_inserts_then_updates(db_session: Session) -> None:
    if db_session.bind is None or db_session.bind.dialect.name != "postgresql":
        pytest.skip("bulk_upsert execution requires PostgreSQL (set TEST_DATABASE_URL)")

    repo: GenericRepository[Widget] = GenericRepository(db_session, Widget)
    spec = UpsertSpec(conflict_columns=("external_id",))

    repo.bulk_upsert([{"external_id": "w-1", "name": "Original", "value": 1}], spec)
    db_session.commit()
    assert repo.get_by_external_id("w-1", column="external_id").name == "Original"  # type: ignore[union-attr]

    # Same external_id -> update; a new one -> insert.
    repo.bulk_upsert(
        [
            {"external_id": "w-1", "name": "Updated", "value": 99},
            {"external_id": "w-2", "name": "Second", "value": 2},
        ],
        spec,
    )
    db_session.commit()
    db_session.expire_all()
    assert repo.count() == 2
    assert repo.get_by_external_id("w-1", column="external_id").name == "Updated"  # type: ignore[union-attr]
    assert repo.get_by_external_id("w-1", column="external_id").value == 99  # type: ignore[union-attr]
