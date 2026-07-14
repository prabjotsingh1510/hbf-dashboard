"""FastAPI application entrypoint.

Wires the backend foundation together: settings, logging, startup validation, the database
lifecycle, exception handlers, request-context middleware, and the system router. Run with::

    uvicorn app.main:app --reload

The application is assembled by :func:`create_app`. Per-process resources (the database/engine)
are created in the ``lifespan`` handler and stored on ``app.state`` rather than as module globals,
so the connection pool's lifetime is tied to the application instance.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlparse

from fastapi import FastAPI
from loguru import logger

from app.api.system import router as system_router
from app.core.buildinfo import get_python_version
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.scheduler import register_jobs
from app.core.validation import validate_runtime
from app.db.database import Database


def _safe_database_url(url: str) -> str:
    """Return the database URL with any password masked, safe for logging."""
    parsed = urlparse(url)
    if parsed.password:
        return url.replace(f":{parsed.password}@", ":***@", 1)
    return url


def _log_startup_banner(settings: Settings) -> None:
    """Log a concise startup banner (name, version, environment, python, database, log level)."""
    logger.info("=" * 64)
    logger.info("{} v{}", settings.app_name, settings.version)
    logger.info("Environment : {}", settings.environment)
    logger.info("Python      : {}", get_python_version())
    logger.info("Database    : {}", _safe_database_url(settings.database_url))
    logger.info("Log level   : {}", settings.log_level)
    logger.info("=" * 64)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown resources.

    Startup: configure logging, validate the runtime (fail fast), log a banner, build the
    :class:`Database`, register the (empty) scheduler, and probe connectivity (non-fatal). Shutdown:
    dispose of the connection pool.
    """
    settings = get_settings()
    configure_logging(settings)
    validate_runtime(settings)  # fail fast on an unfit runtime
    _log_startup_banner(settings)

    database = Database(settings)
    app.state.settings = settings
    app.state.db = database

    register_jobs(app)

    if database.ping():
        logger.info(
            "Database connection established (migration revision: {}).",
            database.current_revision() or "none",
        )
    else:
        logger.warning(
            "Database not reachable at startup; /health will report 'disconnected' until it is."
        )

    try:
        yield
    finally:
        database.dispose()
        logger.info("Shutting down {}.", settings.app_name)


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        summary="Internal analytics & executive reporting backend for Dabble.",
        lifespan=lifespan,
    )

    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware)
    app.include_router(system_router)

    return app


app = create_app()
