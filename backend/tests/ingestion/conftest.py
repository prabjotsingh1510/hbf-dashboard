"""Shared fixtures for ingestion tests that need the real schema.

These exercise ``raw.*`` UPSERTs and the ``system.*`` bookkeeping tables, so they need PostgreSQL: the
raw write path is ``INSERT ... ON CONFLICT`` and the models use BIGINT identity keys, neither of which
is portable to SQLite. Following the project convention they skip unless ``TEST_DATABASE_URL`` points
at a **throwaway** database.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, create_engine, text

import app.db.models  # noqa: F401 - registers every model on Base.metadata
from app.core.constants import SCHEMA_ANALYTICS, SCHEMA_RAW, SCHEMA_REF, SCHEMA_SYSTEM
from app.db.base import Base


@pytest.fixture(scope="session")
def pg_engine() -> Iterator[Engine]:
    """Engine against the throwaway PostgreSQL database, with the full schema created."""
    url = os.environ.get("TEST_DATABASE_URL")
    if not url or not url.startswith("postgresql"):
        pytest.skip("Ingestion tests against the real schema require PostgreSQL (set TEST_DATABASE_URL)")
    engine = create_engine(url)
    with engine.begin() as connection:
        for schema in (SCHEMA_RAW, SCHEMA_REF, SCHEMA_ANALYTICS, SCHEMA_SYSTEM):
            connection.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()
