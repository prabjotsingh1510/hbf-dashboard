"""Repository layer — the only code that talks to SQLAlchemy models.

Exposes the reusable base/generic repositories, the UPSERT framework, and pagination value objects.
Connectors and services depend on these, never on the ORM directly.
"""

from app.repositories.base import DEFAULT_BATCH_SIZE, BaseRepository
from app.repositories.generic import GenericRepository
from app.repositories.pagination import Page, PageParams
from app.repositories.upsert import (
    ConflictAction,
    UpsertSpec,
    build_upsert_statement,
)

__all__ = [
    "DEFAULT_BATCH_SIZE",
    "BaseRepository",
    "ConflictAction",
    "GenericRepository",
    "Page",
    "PageParams",
    "UpsertSpec",
    "build_upsert_statement",
]
