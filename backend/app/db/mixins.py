"""Reusable declarative mixins (data only — never business logic).

``sort_order`` is used so mixin columns land in a predictable position regardless of the mixin
order in a model's bases: the primary key first, audit/lifecycle columns last.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column


class IntegerPrimaryKeyMixin:
    """Surrogate ``BIGINT`` identity primary key used by every table.

    This is an internal analytics system, so surrogate ``BIGINT`` keys are preferred over UUIDs:
    faster joins, smaller indexes, simpler SQL, and easier debugging. External platform identifiers
    (``shopify_order_id``, ``meta_campaign_id``, …) are always stored in their own columns and never
    used as the primary key.
    """

    id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True, sort_order=-100
    )


class TimestampMixin:
    """Row-lifecycle timestamps maintained by the database (in *our* system, not the source).

    ``created_at`` is set on first insert; ``updated_at`` refreshes on every update — which, for the
    immutable raw layer, only ever happens via an UPSERT of the same source id.
    """

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, sort_order=100
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
        sort_order=101,
    )


class AuditMixin:
    """Human-audit columns for admin-maintained reference/config tables.

    Justified only for tables that *people* edit (brands, categories, marketplace/campaign mappings):
    recording who created or last changed a business-config row gives an audit trail. Machine-written
    raw and analytics tables deliberately do NOT use this mixin — there is no human actor to record.
    """

    created_by: Mapped[str | None] = mapped_column(String(255), nullable=True, sort_order=110)
    updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True, sort_order=111)


class SoftDeleteMixin:
    """Soft-delete marker (``deleted_at``; ``NULL`` means active).

    Justified only for reference dimensions that are foreign-key targets (marketplace, brand,
    category, mappings): retiring one must not orphan the historical analytics rows that reference it,
    so we deactivate instead of hard-deleting. The raw layer is never deleted, and analytics is
    rebuilt wholesale — neither needs soft deletes, so neither uses this mixin.
    """

    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, sort_order=120
    )
