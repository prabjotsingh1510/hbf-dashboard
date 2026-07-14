"""Configuration value objects for the Integration SDK.

These are plain Pydantic models (validated, immutable-ish config), not environment settings — secrets
never live here. A connector composes an :class:`IntegrationConfig` (base URL + timeouts + retry +
rate-limit policy) and passes it to :class:`~app.integrations.base.client.BaseHTTPClient`.
"""

from __future__ import annotations

import httpx
from pydantic import BaseModel, ConfigDict, Field


class TimeoutConfig(BaseModel):
    """Per-phase HTTP timeouts (seconds)."""

    model_config = ConfigDict(extra="forbid")

    connect: float = Field(default=10.0, gt=0)
    read: float = Field(default=30.0, gt=0)
    write: float = Field(default=30.0, gt=0)
    pool: float = Field(default=10.0, gt=0)

    def to_httpx(self) -> httpx.Timeout:
        """Build the equivalent :class:`httpx.Timeout`."""
        return httpx.Timeout(connect=self.connect, read=self.read, write=self.write, pool=self.pool)


class RetryConfig(BaseModel):
    """Retry policy: how many times, how long to back off, and what is retryable."""

    model_config = ConfigDict(extra="forbid")

    max_retries: int = Field(default=3, ge=0, description="Retries *after* the first attempt.")
    backoff_factor: float = Field(default=0.5, gt=0, description="Base seconds for exponential backoff.")
    max_backoff: float = Field(default=30.0, gt=0, description="Ceiling for a single backoff wait.")
    jitter: bool = Field(default=True, description="Apply full jitter to backoff delays.")
    respect_retry_after: bool = Field(default=True, description="Honor a server Retry-After header.")
    retry_status_codes: frozenset[int] = Field(
        default=frozenset({429, 500, 502, 503, 504}),
        description="HTTP status codes that trigger a retry.",
    )


class RateLimitConfig(BaseModel):
    """Client-side rate limiting via a token bucket."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(default=False, description="Enable client-side rate limiting.")
    rate: float = Field(default=5.0, gt=0, description="Sustained requests per second (bucket refill).")
    capacity: int = Field(default=10, ge=1, description="Burst capacity (bucket size).")


class IntegrationConfig(BaseModel):
    """Everything a :class:`BaseHTTPClient` needs to talk to one platform."""

    model_config = ConfigDict(extra="forbid")

    base_url: str = Field(description="Base URL for the platform API.")
    timeout: TimeoutConfig = Field(default_factory=TimeoutConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    rate_limit: RateLimitConfig = Field(default_factory=RateLimitConfig)
    default_headers: dict[str, str] = Field(default_factory=dict)
    user_agent: str = Field(default="dabble-analytics-integration/0.1")
    verify_ssl: bool = Field(default=True)
