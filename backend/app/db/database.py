"""Database lifecycle owner.

:class:`Database` bundles the engine and session factory behind a single object with an explicit
lifecycle (construct on startup, ``dispose`` on shutdown) and a lightweight ``ping`` used by the
health endpoint. A single instance is stored on ``app.state.db`` so the connection pool is tied to
the application instance rather than being a module-level global.
"""

from __future__ import annotations

from loguru import logger
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.engine import create_engine_from_settings
from app.db.session import create_session_factory


class Database:
    """Owns the SQLAlchemy engine and session factory for the process lifetime."""

    def __init__(self, settings: Settings) -> None:
        self._engine: Engine = create_engine_from_settings(settings)
        self._session_factory: sessionmaker[Session] = create_session_factory(self._engine)

    @property
    def engine(self) -> Engine:
        """The underlying SQLAlchemy engine (connection pool)."""
        return self._engine

    @property
    def session_factory(self) -> sessionmaker[Session]:
        """The configured session factory used to create request-scoped sessions."""
        return self._session_factory

    def ping(self) -> bool:
        """Return ``True`` if the database answers a trivial ``SELECT 1``.

        Never raises: connectivity failures are logged and reported as ``False`` so the health
        endpoint can degrade gracefully rather than error.
        """
        try:
            with self._engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            return True
        except SQLAlchemyError as exc:
            logger.warning("Database health check failed: {}", exc)
            return False

    def current_revision(self) -> str | None:
        """Return the applied Alembic revision from ``alembic_version``, or ``None`` if unavailable.

        Read-only and never raises: any error (no connection, table absent, migrations not yet run)
        is reported as ``None`` so health/readiness checks can degrade gracefully.
        """
        try:
            with self._engine.connect() as connection:
                row = connection.execute(text("SELECT version_num FROM alembic_version")).first()
            return str(row[0]) if row is not None else None
        except SQLAlchemyError:
            return None

    def dispose(self) -> None:
        """Dispose of the connection pool. Called once during application shutdown."""
        self._engine.dispose()
        logger.debug("Database engine disposed.")
