"""Response models for the system endpoints (``/`` and ``/health``)."""

from __future__ import annotations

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
