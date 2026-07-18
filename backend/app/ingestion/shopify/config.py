"""Shopify connector configuration.

Extends :class:`~app.ingestion.config.ConnectorConfig` with the operational knobs a Shopify sync
needs. ``ConnectorConfig`` sets ``extra="forbid"``, so these must be declared here rather than
attached ad hoc — reading them off the base config would silently never fire.

Credentials are **not** here: the access token lives in
:class:`~app.integrations.shopify.config.ShopifyConfig` (env-backed). This object carries only what
governs *a run*.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import Field

from app.ingestion.config import ConnectorConfig

#: Shopify's maximum page size for REST list endpoints.
SHOPIFY_MAX_PAGE_SIZE = 250

#: Shopify caps `location_ids` / `inventory_item_ids` on inventory_levels at 50 per request.
SHOPIFY_MAX_INVENTORY_LOCATION_IDS = 50


class ShopifyConnectorConfig(ConnectorConfig):
    """Operational configuration for a Shopify ingestion run."""

    source: str = Field(default="shopify", description="Written to system.etl_runs.source.")
    page_size: int = Field(
        default=SHOPIFY_MAX_PAGE_SIZE,
        ge=1,
        le=SHOPIFY_MAX_PAGE_SIZE,
        description="Records per Shopify page (`limit`); Shopify caps this at 250.",
    )
    updated_at_min: datetime | None = Field(
        default=None,
        description="Only fetch records updated at/after this time. A stored watermark wins over it.",
    )
    updated_at_max: datetime | None = Field(
        default=None, description="Only fetch records updated at/before this time."
    )
    order_status: str = Field(
        default="any",
        description="Shopify `status` filter for orders; 'any' includes cancelled/archived.",
    )
    product_status: str | None = Field(
        default=None,
        description="Shopify `status` filter for products (active/archived/draft). None = all.",
    )
    per_order_page_size: int = Field(
        default=50,
        ge=1,
        le=SHOPIFY_MAX_PAGE_SIZE,
        description=(
            "Orders per page for jobs that make one sub-request per order (refunds, transactions). "
            "Smaller than `page_size` on purpose: those sub-requests run inside the page's "
            "transaction, so a large page would hold it open for minutes at Shopify's rate limit."
        ),
    )
    location_ids: list[int] | None = Field(
        default=None,
        description=(
            "Locations to read inventory for. Left unset, the inventory job discovers them from "
            "/locations.json. Shopify caps this at 50 per request."
        ),
    )
    inventory_snapshot_date: date | None = Field(
        default=None,
        description=(
            "Snapshot date stamped on inventory rows. Defaults to today (UTC). Set it only to "
            "reproduce or backfill a specific day."
        ),
    )
