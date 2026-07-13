"""Shared pytest fixtures.

A dummy ``DATABASE_URL`` is set before the application is imported so ``Settings`` validates and
the app can be constructed without a live database. Engine creation is lazy (no connection is
opened at construction time), so this is safe. Tests that exercise ``/health`` override the
``get_database`` dependency with a fake, so no real database is ever required.
"""

from __future__ import annotations

import os
from collections.abc import Iterator

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test")
os.environ.setdefault("ENVIRONMENT", "development")

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """A TestClient with the application's lifespan active."""
    with TestClient(app) as test_client:
        yield test_client
