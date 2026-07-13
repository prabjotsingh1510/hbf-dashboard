"""Project-wide constants (values only — no logic).

Centralizing the PostgreSQL schema names here keeps them consistent across every model's
``__table_args__`` and the Alembic migration, and gives one place to change them.
"""

from __future__ import annotations

from typing import Final

# PostgreSQL schema names — see docs/ARCHITECTURE.md §3.
SCHEMA_RAW: Final[str] = "raw"
SCHEMA_REF: Final[str] = "ref"
SCHEMA_ANALYTICS: Final[str] = "analytics"
SCHEMA_SYSTEM: Final[str] = "system"

# Ordered for creation (parents first) and reverse-ordered for teardown in migrations.
ALL_SCHEMAS: Final[tuple[str, ...]] = (
    SCHEMA_RAW,
    SCHEMA_REF,
    SCHEMA_ANALYTICS,
    SCHEMA_SYSTEM,
)
