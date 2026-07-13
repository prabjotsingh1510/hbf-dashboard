"""SQLAlchemy Engine construction.

The engine owns the connection pool and is expensive to create, so exactly one is built per
process. It is intentionally *not* a module-level global: the application constructs a single
:class:`~app.db.database.Database` during startup and stores it on ``app.state`` (see
``app/main.py``), tying the pool's lifecycle to the FastAPI application instance.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, create_engine

from app.core.config import Settings


def create_engine_from_settings(settings: Settings) -> Engine:
    """Build a synchronous SQLAlchemy :class:`Engine` from application settings.

    ``pool_pre_ping`` validates pooled connections before use (protecting against databases that
    drop idle connections), and ``pool_recycle`` proactively refreshes connections older than the
    interval. ``echo`` is driven by ``SQL_ECHO`` for development diagnostics only.

    For PostgreSQL a ``connect_timeout`` is applied so an unreachable database fails fast (keeping
    startup and the health check responsive) rather than blocking on the OS TCP timeout. The option
    is libpq-specific, so it is only passed for ``postgresql`` URLs.
    """
    connect_args: dict[str, Any] = {}
    if settings.database_url.startswith("postgresql"):
        connect_args["connect_timeout"] = settings.db_connect_timeout

    return create_engine(
        settings.database_url,
        echo=settings.sql_echo,
        pool_pre_ping=True,
        pool_recycle=1800,
        connect_args=connect_args,
    )
