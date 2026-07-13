"""System endpoints: service metadata (``/``) and health (``/health``).

These are process/infrastructure endpoints, deliberately unversioned and separate from the future
``/api/v1`` business routers. They contain no business logic — the health check only probes
database connectivity.
"""

from __future__ import annotations

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.api.deps import DatabaseDep, SettingsDep
from app.schemas.system import HealthResponse, RootResponse

router = APIRouter(tags=["system"])


@router.get("/", response_model=RootResponse, summary="Service metadata")
def read_root(settings: SettingsDep) -> RootResponse:
    """Return the service name, running status, and version."""
    return RootResponse(service=settings.app_name, status="running", version=settings.version)


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": HealthResponse,
            "description": "The API is up but the database is unreachable.",
        }
    },
)
def health_check(database: DatabaseDep) -> HealthResponse | JSONResponse:
    """Report API liveness and database connectivity.

    Returns ``200`` with ``database='connected'`` when the database answers, otherwise ``503`` with
    ``database='disconnected'`` (the API process itself is still 'healthy' — it is responding).
    """
    if database.ping():
        return HealthResponse(api="healthy", database="connected")

    unhealthy = HealthResponse(api="healthy", database="disconnected")
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=unhealthy.model_dump(),
    )
