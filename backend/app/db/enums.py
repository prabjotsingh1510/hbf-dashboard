"""Enumerations used across the data model.

Two kinds live here, deliberately:

* **PostgreSQL-native ENUM column types** — small, fixed value sets on *our own normalized tables*
  where a typed column is the right tool: :class:`OrderStatus` (``analytics.fact_orders``),
  :class:`SyncStatus` (``system.*``), and :class:`AdPlatform` (``ref.campaign_mapping`` /
  ``analytics.fact_marketing``). The shared ``*_enum`` type objects are reused across columns so the
  underlying PostgreSQL type is created exactly once.

* **Code-level enums / seed values** — :class:`MarketplaceSlug`, :class:`CurrencyCode`, and
  :class:`CampaignStatus`. These are NOT database column types. ``marketplace`` and ``currency`` are
  reference *tables* (the DB source of truth, FK-joined and attribute-bearing); these enums exist so
  code and seed data can refer to known rows without hardcoding strings. ``CampaignStatus`` is kept
  code-level because raw campaign tables store the platform's status *verbatim* (raw fidelity), and
  normalization to this enum happens later in the business-logic layer.

Enum *values* are lowercase strings (or ISO codes) so the stored representation is stable and
readable independent of the Python member names.
"""

from __future__ import annotations

import enum

from sqlalchemy import Enum as SAEnum

from app.core.constants import SCHEMA_ANALYTICS, SCHEMA_REF, SCHEMA_SYSTEM


class OrderStatus(enum.Enum):
    """Normalized, cleaned lifecycle state of an order (see docs/kpi_definitions.md cleaning rules)."""

    CLEAN = "clean"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"
    PARTIALLY_REFUNDED = "partially_refunded"
    FRAUD = "fraud"
    VOIDED = "voided"


class SyncStatus(enum.Enum):
    """Outcome of an ETL run, per-API sync log, or report-generation run."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class AdPlatform(enum.Enum):
    """Advertising platform discriminator (Meta / Google) used to unify marketing data."""

    META = "meta"
    GOOGLE = "google"


class CampaignStatus(enum.Enum):
    """Normalized campaign status (code-level; raw tables keep the platform's verbatim status)."""

    ACTIVE = "active"
    PAUSED = "paused"
    ARCHIVED = "archived"
    REMOVED = "removed"
    UNKNOWN = "unknown"


class MarketplaceSlug(enum.Enum):
    """Stable slugs for the known marketplaces; used to seed/reference ``ref.marketplace`` rows."""

    SHOPIFY = "shopify"
    AMAZON = "amazon"
    BLINKIT = "blinkit"
    FIRSTCRY = "firstcry"


class CurrencyCode(enum.Enum):
    """ISO-4217 codes for the currencies we expect; used to seed/reference ``ref.currency`` rows."""

    INR = "INR"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    """Return an enum's stored string values (used by SQLAlchemy ``values_callable``)."""
    return [member.value for member in enum_cls]


# --- Shared PostgreSQL-native ENUM type objects (created once, reused across columns) ---
order_status_enum: SAEnum = SAEnum(
    OrderStatus,
    name="order_status",
    schema=SCHEMA_ANALYTICS,
    values_callable=_enum_values,
    native_enum=True,
    create_type=True,
)

sync_status_enum: SAEnum = SAEnum(
    SyncStatus,
    name="sync_status",
    schema=SCHEMA_SYSTEM,
    values_callable=_enum_values,
    native_enum=True,
    create_type=True,
)

ad_platform_enum: SAEnum = SAEnum(
    AdPlatform,
    name="ad_platform",
    schema=SCHEMA_REF,
    values_callable=_enum_values,
    native_enum=True,
    create_type=True,
)
