"""Declarative base for all ORM models.

No models are defined in the backend-foundation milestone. The base (and its metadata naming
convention) exists so that later milestones can define models under
``app/db/models/{raw,reference,analytics}`` and Alembic autogenerate produces stable, predictable
constraint names.

Policy reminder: raw-layer tables are append-only — ingestion INSERTs or UPSERTs and never UPDATEs
or DELETEs historical rows.
"""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# Deterministic constraint naming so Alembic autogenerate produces stable names across machines.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Common declarative base shared by every ORM model in the project."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
