"""Application configuration.

All configuration is sourced from the environment (a local ``.env`` file in development) via
Pydantic Settings. Nothing is hardcoded. ``get_settings()`` is cached so the environment is read
once per process and the resulting object can be injected as a dependency.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import __version__


class Settings(BaseSettings):
    """Strongly-typed application settings loaded from the environment.

    Environment variables are matched case-insensitively, so ``DATABASE_URL`` populates
    ``database_url``. ``DATABASE_URL`` is required and has no default — the application refuses to
    start without an explicit database target.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # --- Application -----------------------------------------------------------------------
    app_name: str = Field(
        default="Dabble Analytics Backend",
        description="Human-readable service name, surfaced by the root endpoint.",
    )
    environment: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Deployment environment; switches logging format and diagnostics.",
    )
    version: str = Field(
        default=__version__,
        description="Application version, surfaced by the root endpoint.",
    )

    # --- Logging ---------------------------------------------------------------------------
    log_level: str = Field(default="INFO", description="Minimum log level for all sinks.")
    log_dir: str = Field(default="logs", description="Directory for rotating file logs.")

    # --- Database --------------------------------------------------------------------------
    database_url: str = Field(
        ...,
        description=(
            "SQLAlchemy database URL, e.g. "
            "postgresql+psycopg://user:password@localhost:5432/dabble_analytics"
        ),
    )
    sql_echo: bool = Field(
        default=False,
        description="Echo SQL statements emitted by SQLAlchemy (development diagnostics only).",
    )
    db_connect_timeout: int = Field(
        default=5,
        description="Seconds to wait for a PostgreSQL connection before failing (fail-fast health).",
    )

    @property
    def is_production(self) -> bool:
        """True when running in the production environment."""
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        """True when running in the development environment."""
        return self.environment == "development"


@lru_cache
def get_settings() -> Settings:
    """Return a process-wide cached :class:`Settings` instance.

    Cached with :func:`functools.lru_cache` so the ``.env`` file and environment are read exactly
    once. This is a memoized factory rather than mutable module-level state, and it is the single
    injection point for settings across the application (see ``app/api/deps.py``).
    """
    return Settings()
