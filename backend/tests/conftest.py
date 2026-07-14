"""Shared pytest fixtures.

A dummy ``DATABASE_URL`` is set before the application is imported so ``Settings`` validates and
the app can be constructed without a live database. Engine creation is lazy (no connection is
opened at construction time), so this is safe. Tests that exercise ``/health`` override the
``get_database`` dependency with a fake, so no real database is ever required.

Data-access-layer fixtures provide a database session bound to a throwaway :class:`Widget` table.
By default this is an in-memory SQLite database (so ``pytest`` works with no external services); set
``TEST_DATABASE_URL`` to a PostgreSQL URL to run the full suite (including the PostgreSQL-only UPSERT
execution test) against real Postgres.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test")
os.environ.setdefault("ENVIRONMENT", "development")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, delete
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from tests.support import SupportBase, Widget


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """A TestClient with the application's lifespan active."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def dal_engine() -> Iterator[Engine]:
    """Session-wide engine for data-access tests (SQLite in-memory unless TEST_DATABASE_URL is set)."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        engine = create_engine(url)
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    SupportBase.metadata.create_all(engine)
    try:
        yield engine
    finally:
        SupportBase.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture()
def db_session(dal_engine: Engine) -> Iterator[Session]:
    """A function-scoped session; the Widget table is emptied after each test for isolation."""
    factory = sessionmaker(bind=dal_engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.execute(delete(Widget))
        session.commit()
        session.close()
