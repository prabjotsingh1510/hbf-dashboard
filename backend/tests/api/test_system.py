"""Tests for the system endpoints (``/``, ``/health``, ``/ready``, ``/version``).

The health/ready tests override the ``get_database`` dependency with a fake so they verify the
endpoint logic without needing a real database — demonstrating that the DI seam is testable.
"""

from __future__ import annotations

import pathlib
import tomllib

from fastapi.testclient import TestClient

from app import __version__
from app.api.deps import get_database
from app.main import app


class _FakeDatabase:
    """Minimal stand-in for :class:`app.db.database.Database` used in health/ready tests."""

    def __init__(self, *, healthy: bool, revision: str | None = "abc123") -> None:
        self._healthy = healthy
        self._revision = revision

    def ping(self) -> bool:
        return self._healthy

    def current_revision(self) -> str | None:
        return self._revision if self._healthy else None


def _use_fake_db(*, healthy: bool, revision: str | None = "abc123") -> None:
    app.dependency_overrides[get_database] = lambda: _FakeDatabase(
        healthy=healthy, revision=revision
    )


def test_root_returns_service_metadata(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "service": "Dabble Analytics Backend",
        "status": "running",
        "version": __version__,
    }


def test_health_connected(client: TestClient) -> None:
    _use_fake_db(healthy=True, revision="rev123")
    try:
        response = client.get("/health")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 200
    body = response.json()
    assert body["api"] == "healthy"
    assert body["database"] == "connected"
    assert body["version"] == __version__
    assert body["environment"] == "development"
    assert body["migration"] == "rev123"
    assert "timestamp" in body


def test_health_disconnected(client: TestClient) -> None:
    _use_fake_db(healthy=False)
    try:
        response = client.get("/health")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 503
    body = response.json()
    assert body["api"] == "healthy"
    assert body["database"] == "disconnected"
    assert body["migration"] is None


def test_ready_when_database_and_migration_ok(client: TestClient) -> None:
    _use_fake_db(healthy=True, revision="rev123")
    try:
        response = client.get("/ready")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 200
    body = response.json()
    assert body["ready"] is True
    assert body["migration"] == "applied"
    assert body["checks"] == {"database": True, "migration": True, "configuration": True}


def test_ready_false_when_database_down(client: TestClient) -> None:
    _use_fake_db(healthy=False)
    try:
        response = client.get("/ready")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 503
    body = response.json()
    assert body["ready"] is False
    assert body["database"] == "disconnected"
    assert body["migration"] == "unknown"


def test_ready_false_when_migration_not_applied(client: TestClient) -> None:
    _use_fake_db(healthy=True, revision=None)  # DB up but no migration applied
    try:
        response = client.get("/ready")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 503
    body = response.json()
    assert body["ready"] is False
    assert body["migration"] == "not_applied"


def test_packaged_version_matches_the_reported_version() -> None:
    """``pyproject.toml`` and ``app.__version__`` must agree.

    Regression: they silently diverged — the package shipped ``0.1.0`` from Milestone 2 through the
    ``v0.3.0`` and ``v0.4.0`` tags, so ``/health`` could not identify the running build. It survived
    because the endpoint tests asserted the literal ``"0.1.0"`` instead of the source of truth, pinning
    the stale value rather than catching it.
    """
    pyproject = tomllib.loads(
        (pathlib.Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    )
    assert pyproject["project"]["version"] == __version__


def test_version(client: TestClient) -> None:
    response = client.get("/version")
    assert response.status_code == 200
    body = response.json()
    assert body["version"] == __version__
    assert body["python_version"]
    assert "git_sha" in body
    assert "build_timestamp" in body
