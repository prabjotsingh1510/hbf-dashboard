"""Strongly-typed Shopify configuration.

Loads store, API version, and (optional) access token from the ``SHOPIFY_*`` environment variables,
and composes the SDK timeout/rate-limit/retry configs. The access token is **never required** in this
milestone — an empty placeholder is allowed so the infrastructure and dry-run work without credentials.
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.integrations.config import IntegrationConfig, RateLimitConfig, RetryConfig, TimeoutConfig
from app.integrations.shopify.retry import build_shopify_retry_config

_API_VERSION_RE = re.compile(r"^\d{4}-\d{2}$")


def _default_rate_limit() -> RateLimitConfig:
    # Shopify REST standard plan: ~2 requests/second, bucket of 40.
    return RateLimitConfig(enabled=True, rate=2.0, capacity=40)


class ShopifyConfig(BaseSettings):
    """Configuration for the Shopify connector (env-driven, with SDK sub-configs)."""

    model_config = SettingsConfigDict(
        env_prefix="SHOPIFY_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    store: str = Field(
        default="example-store",
        description="Store subdomain (the '<store>' in <store>.myshopify.com).",
    )
    api_version: str = Field(default="2024-01", description="Admin API version, format YYYY-MM.")
    access_token: str | None = Field(
        default=None,
        description="Admin API access token. Optional in this milestone (placeholder allowed).",
    )

    timeout: TimeoutConfig = Field(default_factory=TimeoutConfig)
    rate_limit: RateLimitConfig = Field(default_factory=_default_rate_limit)
    retry: RetryConfig = Field(default_factory=build_shopify_retry_config)
    dry_run: bool = Field(default=True, description="When true, no real requests are made.")

    @field_validator("store", mode="before")
    @classmethod
    def _normalize_store(cls, value: str) -> str:
        """Accept a full URL or ``<store>.myshopify.com`` and reduce it to the store subdomain."""
        text = str(value).strip().rstrip("/")
        if "://" in text:
            text = urlparse(text).netloc or text
        if text.endswith(".myshopify.com"):
            text = text[: -len(".myshopify.com")]
        return text

    @field_validator("api_version")
    @classmethod
    def _validate_api_version(cls, value: str) -> str:
        if not _API_VERSION_RE.match(value):
            raise ValueError(f"SHOPIFY_API_VERSION must look like YYYY-MM, got {value!r}.")
        return value

    @property
    def base_url(self) -> str:
        """The Shopify Admin API base URL for this store."""
        return f"https://{self.store}.myshopify.com"

    @property
    def has_token(self) -> bool:
        """Whether an access token is configured (non-empty)."""
        return bool(self.access_token)

    def to_integration_config(self) -> IntegrationConfig:
        """Build the SDK :class:`IntegrationConfig` used by :class:`ShopifyClient`."""
        return IntegrationConfig(
            base_url=self.base_url,
            timeout=self.timeout,
            retry=self.retry,
            rate_limit=self.rate_limit,
            default_headers={"Accept": "application/json", "Content-Type": "application/json"},
            user_agent="dabble-analytics-shopify/0.1",
        )
