"""Tests for the TransactionManager (commit, rollback, nesting, retry)."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.repositories import GenericRepository
from app.transactions import TransactionManager
from tests.support import Widget


def _repo(session: Session) -> GenericRepository[Widget]:
    return GenericRepository(session, Widget, external_id_column="external_id")


def test_begin_commits_on_success(db_session: Session) -> None:
    tm = TransactionManager(db_session)
    repo = _repo(db_session)
    with tm.begin():
        repo.create({"external_id": "w-1", "name": "N", "value": 1})
    db_session.expire_all()
    assert repo.get_by_external_id("w-1") is not None


def test_begin_rolls_back_on_error(db_session: Session) -> None:
    tm = TransactionManager(db_session)
    repo = _repo(db_session)
    with pytest.raises(RuntimeError):
        with tm.begin():
            repo.create({"external_id": "w-1", "name": "N", "value": 1})
            raise RuntimeError("boom")
    db_session.expire_all()
    assert repo.count() == 0


def test_nested_savepoint_inner_rollback_keeps_outer(db_session: Session) -> None:
    tm = TransactionManager(db_session)
    repo = _repo(db_session)
    with tm.begin():
        repo.create({"external_id": "outer", "name": "N", "value": 1})
        with pytest.raises(RuntimeError):
            with tm.begin():  # SAVEPOINT
                repo.create({"external_id": "inner", "name": "N", "value": 2})
                raise RuntimeError("inner fails")
    db_session.expire_all()
    assert repo.get_by_external_id("outer") is not None
    assert repo.get_by_external_id("inner") is None


def test_run_in_transaction_retries_then_succeeds(db_session: Session) -> None:
    tm = TransactionManager(db_session)
    repo = _repo(db_session)
    attempts = {"count": 0}

    def operation(session: Session) -> str:
        attempts["count"] += 1
        if attempts["count"] < 2:
            raise ValueError("transient")
        repo.create({"external_id": "w-1", "name": "N", "value": 1})
        return "done"

    result = tm.run_in_transaction(operation, retries=2, retry_on=(ValueError,))
    assert result == "done"
    assert attempts["count"] == 2
    db_session.expire_all()
    assert repo.get_by_external_id("w-1") is not None


def test_run_in_transaction_reraises_after_exhausting_retries(db_session: Session) -> None:
    tm = TransactionManager(db_session)

    def always_fails(session: Session) -> None:
        raise ValueError("permanent")

    with pytest.raises(ValueError):
        tm.run_in_transaction(always_fails, retries=1, retry_on=(ValueError,))
