"""FastAPI application entrypoint.

Wires the backend foundation together: settings, logging, the database lifecycle, exception
handlers, and the system router. Run with::

    uvicorn app.main:app --reload

The application is assembled by :func:`create_app`. Per-process resources (the database/engine)
are created in the ``lifespan`` handler and stored on ``app.state`` rather than as module globals,
so the connection pool's lifetime is tied to the application instance.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from loguru import logger

from app.api.system import router as system_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.scheduler import register_jobs
from app.db.database import Database


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown resources.

    Startup: configure logging, build the :class:`Database`, register the (currently empty) job
    scheduler, and probe connectivity (non-fatal — the app still starts if the database is down,
    and ``/health`` reports the truth). Shutdown: dispose of the connection pool.
    """
    settings = get_settings()
    configure_logging(settings)
    logger.info("Starting {} (environment={})", settings.app_name, settings.environment)

    database = Database(settings)
    app.state.settings = settings
    app.state.db = database

    register_jobs(app)

    if database.ping():
        logger.info("Database connection established.")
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
    app.include_router(system_router)

    return app


app = create_app()
