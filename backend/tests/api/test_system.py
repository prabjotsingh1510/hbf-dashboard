"""Tests for the system endpoints (``/`` and ``/health``).

The health tests override the ``get_database`` dependency with a fake so they verify the endpoint
logic (connected vs. disconnected) without needing a real database — demonstrating that the
dependency-injection seam is testable.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api.deps import get_database
from app.main import app


class _FakeDatabase:
    """Minimal stand-in for :class:`app.db.database.Database` used in health tests."""

    def __init__(self, *, healthy: bool) -> None:
        self._healthy = healthy

    def ping(self) -> bool:
        return self._healthy


def test_root_returns_service_metadata(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {
        "service": "Dabble Analytics Backend",
        "status": "running",
        "version": "0.1.0",
    }


def test_health_reports_connected_when_database_reachable(client: TestClient) -> None:
    app.dependency_overrides[get_database] = lambda: _FakeDatabase(healthy=True)
    try:
        response = client.get("/health")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 200
    assert response.json() == {"api": "healthy", "database": "connected"}


def test_health_reports_disconnected_when_database_unreachable(client: TestClient) -> None:
    app.dependency_overrides[get_database] = lambda: _FakeDatabase(healthy=False)
    try:
        response = client.get("/health")
    finally:
        app.dependency_overrides.pop(get_database, None)

    assert response.status_code == 503
    assert response.json() == {"api": "healthy", "database": "disconnected"}
