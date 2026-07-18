"""Meta Graph API endpoint registry — the single source of truth for Marketing API edges.

No Graph URL is built anywhere else in the project; everything goes through :class:`MetaEndpoints`,
mirroring ``shopify/endpoints.py``. Where Shopify has fixed resource paths, Meta hangs edges off an
ad-account node (``act_<id>/campaigns``), so the account id is supplied once at construction. Paths
are relative to the version base URL (``https://graph.facebook.com/<version>``); the client adds the
host.

The default field selections are declared here too, because on the Graph API the fields you get are
the fields you ask for — an edge with no ``fields`` param returns bare ids. Keeping them beside the
edge keeps request-shaping in one reviewable place.
"""

from __future__ import annotations

import enum


class MetaResource(enum.Enum):
    """The Marketing API edges this connector reads (used to iterate in the dry-run/orchestrator)."""

    CAMPAIGNS = "campaigns"
    ADSETS = "adsets"
    ADS = "ads"
    INSIGHTS = "insights"


#: Default field selections per resource. Requested explicitly because the Graph API returns only the
#: fields named; these cover the columns the raw tables carry today plus the ids future grains need.
CAMPAIGN_FIELDS: tuple[str, ...] = (
    "id",
    "account_id",
    "name",
    "objective",
    "status",
    "created_time",
    "updated_time",
)
ADSET_FIELDS: tuple[str, ...] = ("id", "campaign_id", "name", "status", "created_time", "updated_time")
AD_FIELDS: tuple[str, ...] = ("id", "adset_id", "campaign_id", "name", "status", "created_time")
INSIGHT_FIELDS: tuple[str, ...] = (
    "campaign_id",
    "date_start",
    "date_stop",
    "spend",
    "impressions",
    "clicks",
    "reach",
    "actions",
)


class MetaEndpoints:
    """Builds versioned Marketing API edges for one ad account."""

    def __init__(self, api_version: str, account_edge: str) -> None:
        self._api_version = api_version
        #: e.g. ``act_1234567890``; the node every read edge hangs off.
        self._account_edge = account_edge

    @property
    def api_version(self) -> str:
        return self._api_version

    @property
    def account_edge(self) -> str:
        return self._account_edge

    # --- account-level edges (list endpoints) ---
    @property
    def campaigns(self) -> str:
        return f"/{self._account_edge}/campaigns"

    @property
    def adsets(self) -> str:
        return f"/{self._account_edge}/adsets"

    @property
    def ads(self) -> str:
        return f"/{self._account_edge}/ads"

    @property
    def insights(self) -> str:
        """Account-level daily insights. Pair with ``time_increment=1`` for a per-day series."""
        return f"/{self._account_edge}/insights"

    # --- node-level edges (nested; reserved for finer grains) ---
    def campaign_insights(self, campaign_id: str) -> str:
        return f"/{campaign_id}/insights"

    def campaign_adsets(self, campaign_id: str) -> str:
        return f"/{campaign_id}/adsets"

    def adset_ads(self, adset_id: str) -> str:
        return f"/{adset_id}/ads"

    def top_level_paths(self) -> dict[str, str]:
        """Return the account-level edge paths, keyed by resource name."""
        return {
            MetaResource.CAMPAIGNS.value: self.campaigns,
            MetaResource.ADSETS.value: self.adsets,
            MetaResource.ADS.value: self.ads,
            MetaResource.INSIGHTS.value: self.insights,
        }

    def default_fields(self, resource: MetaResource) -> tuple[str, ...]:
        """The default field selection for a resource (see the module docstring on why fields matter)."""
        return _DEFAULT_FIELDS[resource]


_DEFAULT_FIELDS: dict[MetaResource, tuple[str, ...]] = {
    MetaResource.CAMPAIGNS: CAMPAIGN_FIELDS,
    MetaResource.ADSETS: ADSET_FIELDS,
    MetaResource.ADS: AD_FIELDS,
    MetaResource.INSIGHTS: INSIGHT_FIELDS,
}
