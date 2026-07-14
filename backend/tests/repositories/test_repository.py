"""Tests for the generic repository CRUD / bulk / query methods."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from app.exceptions import RepositoryException
from app.repositories import GenericRepository, PageParams
from tests.support import Widget


def _repo(session: Session) -> GenericRepository[Widget]:
    return GenericRepository(session, Widget, external_id_column="external_id")


def test_create_and_get_by_id(db_session: Session) -> None:
    repo = _repo(db_session)
    widget = repo.create({"external_id": "w-1", "name": "One", "value": 1})
    assert widget.id is not None
    assert repo.get_by_id(widget.id) is widget


def test_get_by_external_id(db_session: Session) -> None:
    repo = _repo(db_session)
    repo.create({"external_id": "ext-42", "name": "N", "value": 0})
    found = repo.get_by_external_id("ext-42")
    assert found is not None and found.external_id == "ext-42"
    assert repo.get_by_external_id("missing") is None


def test_get_by_external_id_without_column_configured_raises(db_session: Session) -> None:
    repo = GenericRepository(db_session, Widget)  # no external_id_column
    with pytest.raises(RepositoryException):
        repo.get_by_external_id("x")


def test_exists_and_count(db_session: Session) -> None:
    repo = _repo(db_session)
    repo.create({"external_id": "w-1", "name": "N", "value": 1})
    repo.create({"external_id": "w-2", "name": "N", "value": 2})
    assert repo.exists(external_id="w-1") is True
    assert repo.exists(external_id="nope") is False
    assert repo.count() == 2
    assert repo.count(name="N") == 2


def test_list_filter_order(db_session: Session) -> None:
    repo = _repo(db_session)
    for i in range(3):
        repo.create({"external_id": f"w-{i}", "name": "N", "value": i})
    ordered = repo.list(order_by=Widget.value.desc())
    assert [w.value for w in ordered] == [2, 1, 0]
    filtered = repo.filter(Widget.value >= 1, order_by=Widget.value)
    assert [w.value for w in filtered] == [1, 2]


def test_update_and_delete(db_session: Session) -> None:
    repo = _repo(db_session)
    widget = repo.create({"external_id": "w-1", "name": "Old", "value": 1})
    repo.update(widget, {"name": "New", "value": 9})
    reloaded = repo.get_by_id(widget.id)
    assert reloaded is not None and reloaded.name == "New" and reloaded.value == 9
    repo.delete(widget)
    assert repo.get_by_id(widget.id) is None


def test_bulk_insert(db_session: Session) -> None:
    repo = _repo(db_session)
    rows = [{"external_id": f"w-{i}", "name": "N", "value": i} for i in range(5)]
    inserted = repo.bulk_insert(rows)
    assert inserted == 5
    assert repo.count() == 5


def test_bulk_update_by_pk(db_session: Session) -> None:
    repo = _repo(db_session)
    a = repo.create({"external_id": "a", "name": "N", "value": 1})
    b = repo.create({"external_id": "b", "name": "N", "value": 2})
    updated = repo.bulk_update([{"id": a.id, "value": 10}, {"id": b.id, "value": 20}])
    assert updated == 2
    db_session.expire_all()
    assert repo.get_by_external_id("a").value == 10  # type: ignore[union-attr]
    assert repo.get_by_external_id("b").value == 20  # type: ignore[union-attr]


def test_bulk_update_missing_pk_raises(db_session: Session) -> None:
    repo = _repo(db_session)
    with pytest.raises(RepositoryException):
        repo.bulk_update([{"value": 1}])


def test_paginate(db_session: Session) -> None:
    repo = _repo(db_session)
    for i in range(10):
        repo.create({"external_id": f"w-{i}", "name": "N", "value": i})
    page = repo.paginate(PageParams(page=2, page_size=4), order_by=Widget.value)
    assert page.total == 10
    assert page.pages == 3
    assert page.page == 2
    assert [w.value for w in page.items] == [4, 5, 6, 7]
    assert page.has_next and page.has_previous


def test_repository_requires_model(db_session: Session) -> None:
    with pytest.raises(RepositoryException):
        GenericRepository(db_session)  # type: ignore[type-var]  # no model provided
