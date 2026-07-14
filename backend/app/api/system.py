"""System endpoints: metadata (``/``), health (``/health``), readiness (``/ready``), version.

Process/infrastructure endpoints, deliberately unversioned and separate from the future ``/api/v1``
business routers. They contain no business logic — they only probe connectivity and report state.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.api.deps import DatabaseDep, SettingsDep
from app.core.buildinfo import get_build_timestamp, get_git_sha, get_python_version
from app.schemas.system import (
    HealthResponse,
    ReadinessResponse,
    RootResponse,
    VersionResponse,
)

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
def health_check(settings: SettingsDep, database: DatabaseDep) -> JSONResponse:
    """Report API liveness, database connectivity, version, environment, and migration revision.

    Returns ``200`` when the database answers, otherwise ``503`` (the API itself is still 'healthy' —
    it is responding).
    """
    connected = database.ping()
    payload = HealthResponse(
        api="healthy",
        database="connected" if connected else "disconnected",
        version=settings.version,
        environment=settings.environment,
        timestamp=datetime.now(UTC),
        migration=database.current_revision() if connected else None,
    )
    code = status.HTTP_200_OK if connected else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=jsonable_encoder(payload))


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Readiness check",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "The app is not ready to serve traffic.",
        }
    },
)
def readiness_check(settings: SettingsDep, database: DatabaseDep) -> JSONResponse:
    """Report whether the app is ready to serve traffic.

    Ready only when the database is reachable, configuration loaded, and a migration is applied
    (so the schema exists). Suitable for a Kubernetes readiness probe.
    """
    database_ok = database.ping()
    revision = database.current_revision() if database_ok else None
    migration_ok = revision is not None
    configuration_ok = True  # settings loaded successfully => configuration is valid

    checks = {
        "database": database_ok,
        "migration": migration_ok,
        "configuration": configuration_ok,
    }
    ready = all(checks.values())
    if not database_ok:
        migration_state = "unknown"
    elif migration_ok:
        migration_state = "applied"
    else:
        migration_state = "not_applied"

    payload = ReadinessResponse(
        ready=ready,
        database="connected" if database_ok else "disconnected",
        migration=migration_state,
        checks=checks,
    )
    code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(status_code=code, content=jsonable_encoder(payload))


@router.get("/version", response_model=VersionResponse, summary="Build/version info")
def version(settings: SettingsDep) -> VersionResponse:
    """Return application version, git sha (if available), build timestamp, and Python version."""
    return VersionResponse(
        version=settings.version,
        git_sha=get_git_sha(),
        build_timestamp=get_build_timestamp(),
        python_version=get_python_version(),
    )
