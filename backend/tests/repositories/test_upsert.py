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
