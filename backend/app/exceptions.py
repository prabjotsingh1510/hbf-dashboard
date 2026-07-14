"""Data-access & ingestion exception hierarchy (framework-agnostic).

Kept separate from ``app/core/exceptions.py`` (which owns HTTP response rendering and imports
FastAPI) so the data-access and ingestion layers stay free of any web-framework dependency and can
run in non-web contexts (CLI jobs, cron, tests). If one of these ever propagates to an API request,
the catch-all handler in ``core/exceptions.py`` still renders it as a 500 error envelope.
"""

from __future__ import annotations

from typing import Any


class DataAccessError(Exception):
    """Base class for every error raised by the data-access / ingestion framework."""

    def __init__(self, message: str, *, detail: Any | None = None) -> None:
        self.message = message
        self.detail = detail
        super().__init__(message)


class RepositoryException(DataAccessError):
    """A repository operation failed (query, persistence, or an invalid repository configuration)."""


class MappingException(DataAccessError):
    """A DTO <-> model mapping failed and error collection was disabled (or a hook rejected it)."""


class ValidationException(DataAccessError):
    """Domain/DTO validation failed inside the framework (distinct from Pydantic's ValidationError)."""


class ConnectorException(DataAccessError):
    """A connector or ingestion job failed at the orchestration level."""


class TransactionException(DataAccessError):
    """A transaction could not be started, committed, or rolled back."""
