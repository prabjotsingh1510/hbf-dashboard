"""Response models for the system endpoints (``/``, ``/health``, ``/ready``, ``/version``)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class RootResponse(BaseModel):
    """Service identity returned by ``GET /``."""

    service: str = Field(description="Human-readable service name.")
    status: str = Field(description="Process status, e.g. 'running'.")
    version: str = Field(description="Application version.")


class HealthResponse(BaseModel):
    """Health report returned by ``GET /health``."""

    api: str = Field(description="API process health, e.g. 'healthy'.")
    database: str = Field(description="Database connectivity, 'connected' or 'disconnected'.")
    version: str = Field(description="Application version.")
    environment: str = Field(description="Deployment environment.")
    timestamp: datetime = Field(description="UTC time the health check ran.")
    migration: str | None = Field(
        default=None, description="Applied Alembic revision, or null if unavailable."
    )


class ReadinessResponse(BaseModel):
    """Readiness report returned by ``GET /ready`` (is the app ready to serve traffic?)."""

    ready: bool = Field(description="True only if every readiness check passed.")
    database: str = Field(description="Database connectivity, 'connected' or 'disconnected'.")
    migration: str = Field(description="'applied', 'not_applied', or 'unknown'.")
    checks: dict[str, bool] = Field(description="Per-check results.")


class VersionResponse(BaseModel):
    """Build/version information returned by ``GET /version``."""

    version: str = Field(description="Application version.")
    git_sha: str | None = Field(default=None, description="Short git commit sha, if available.")
    build_timestamp: str | None = Field(
        default=None, description="Build timestamp (set by CI), if available."
    )
    python_version: str = Field(description="Running Python version.")
