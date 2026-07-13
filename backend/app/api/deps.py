"""FastAPI dependency-injection providers.

Centralizes the three injectable concerns for this milestone — application settings, the database
(and request-scoped sessions), and the logger. Endpoints depend on these providers rather than
importing globals directly, which keeps handlers testable via ``app.dependency_overrides``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, Annotated, cast

from fastapi import Depends, Request
from loguru import logger as _logger
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.config import get_settings as _get_settings
from app.db.database import Database

if TYPE_CHECKING:  # Import only for typing to avoid any runtime import surprises.
    from loguru import Logger


def get_settings() -> Settings:
    """Provide the process-wide cached application settings."""
    return _get_settings()


def get_database(request: Request) -> Database:
    """Provide the :class:`Database` created during application startup.

    Read from ``app.state`` (rather than a module global) so the pool lifecycle is owned by the
    application instance and can be swapped in tests.
    """
    return cast(Database, request.app.state.db)


def get_db(database: Annotated[Database, Depends(get_database)]) -> Iterator[Session]:
    """Yield a request-scoped SQLAlchemy session and guarantee cleanup.

    Rolls back on error and always closes the session, returning the connection to the pool.
    """
    session = database.session_factory()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_logger() -> Logger:
    """Provide the shared Loguru logger."""
    return _logger


# Convenience aliases for annotating endpoint signatures.
SettingsDep = Annotated[Settings, Depends(get_settings)]
DatabaseDep = Annotated[Database, Depends(get_database)]
SessionDep = Annotated[Session, Depends(get_db)]
