"""Strongly-typed Meta Ads configuration.

Loads the Graph API version, ad-account id, and access token from the ``META_*`` environment
variables and composes the SDK timeout/rate-limit/retry configs — the exact shape as
``shopify/config.py``, so the SDK client is constructed identically for both platforms.

The access token is **never required** in this milestone: an empty placeholder is allowed so the
infrastructure and dry-run work without credentials. App id / app secret are reserved for the future
OAuth/system-user flow and are not used to sign requests here.
"""

from __future__ import annotations

import re

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.integrations.config import IntegrationConfig, RateLimitConfig, RetryConfig, TimeoutConfig
from app.integrations.meta.retry import build_meta_retry_config

#: Graph API versions look like ``v19.0``.
_API_VERSION_RE = re.compile(r"^v\d+\.\d+$")

#: Meta ad-account ids are numeric; the Graph edge prefixes them with ``act_``.
_ACT_PREFIX = "act_"


def _default_rate_limit() -> RateLimitConfig:
    # Meta's Marketing API is generous but usage-based; a conservative client-side cap avoids
    # tripping the app-usage limit during a backfill. Tune per ad account later.
    return RateLimitConfig(enabled=True, rate=5.0, capacity=20)


class MetaConfig(BaseSettings):
    """Configuration for the Meta Ads connector (env-driven, with SDK sub-configs)."""

    model_config = SettingsConfigDict(
        env_prefix="META_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    account_id: str = Field(
        default="0",
        description="Ad-account id, digits only. The 'act_' prefix is added when building edges.",
    )
    api_version: str = Field(default="v19.0", description="Graph API version, format vNN.N.")
    access_token: str | None = Field(
        default=None,
        description="Graph API access token. Optional in this milestone (placeholder allowed).",
    )
    # Reserved for the future OAuth / system-user token flow. Not used to sign requests yet.
    app_id: str | None = Field(default=None, description="Meta app id (future OAuth).")
    app_secret: str | None = Field(default=None, description="Meta app secret (future OAuth).")

    timeout: TimeoutConfig = Field(default_factory=TimeoutConfig)
    rate_limit: RateLimitConfig = Field(default_factory=_default_rate_limit)
    retry: RetryConfig = Field(default_factory=build_meta_retry_config)
    dry_run: bool = Field(default=True, description="When true, no real requests are made.")

    @field_validator("account_id", mode="before")
    @classmethod
    def _normalize_account_id(cls, value: str) -> str:
        """Accept ``act_123``, ``123``, or a full edge and reduce to the bare digits."""
        text = str(value).strip()
        if text.startswith(_ACT_PREFIX):
            text = text[len(_ACT_PREFIX) :]
        return text

    @field_validator("api_version")
    @classmethod
    def _validate_api_version(cls, value: str) -> str:
        if not _API_VERSION_RE.match(value):
            raise ValueError(f"api_version must look like 'v19.0', got {value!r}.")
        return value

    @property
    def base_url(self) -> str:
        """The Graph API base URL for this version."""
        return f"https://graph.facebook.com/{self.api_version}"

    @property
    def account_edge(self) -> str:
        """The ad-account node id used to build campaign/adset/ad/insight edges (``act_<id>``)."""
        return f"{_ACT_PREFIX}{self.account_id}"

    @property
    def has_token(self) -> bool:
        """Whether an access token is configured (non-empty)."""
        return bool(self.access_token)

    def to_integration_config(self) -> IntegrationConfig:
        """Build the SDK :class:`IntegrationConfig` used by :class:`MetaClient`."""
        return IntegrationConfig(
            base_url=self.base_url,
            timeout=self.timeout,
            retry=self.retry,
            rate_limit=self.rate_limit,
            default_headers={"Accept": "application/json"},
            user_agent="dabble-analytics-meta/0.1",
        )
