"""Shopify retry configuration.

The retry *mechanism* (loop, backoff, jitter, Retry-After handling, metrics, logging) lives in the
Integration SDK (``BaseHTTPClient`` + ``RetryPolicy``). This module only supplies Shopify-tuned
defaults — retry 429 and 5xx with exponential backoff and a bounded number of attempts — so the
behaviour is not reimplemented here.
"""

from __future__ import annotations

from app.integrations.config import RetryConfig
from app.integrations.retry.policy import RetryPolicy

#: Shopify retries throttling (429) and transient server errors (5xx).
SHOPIFY_RETRY_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def build_shopify_retry_config(
    *, max_retries: int = 5, backoff_factor: float = 1.0, max_backoff: float = 60.0
) -> RetryConfig:
    """Build a :class:`RetryConfig` with Shopify defaults (429 + 5xx, exp backoff, honor Retry-After)."""
    return RetryConfig(
        max_retries=max_retries,
        backoff_factor=backoff_factor,
        max_backoff=max_backoff,
        jitter=True,
        respect_retry_after=True,
        retry_status_codes=SHOPIFY_RETRY_STATUS_CODES,
    )


def build_shopify_retry_policy(config: RetryConfig | None = None) -> RetryPolicy:
    """Build a :class:`RetryPolicy` from a Shopify retry config (defaults applied if omitted)."""
    return RetryPolicy(config or build_shopify_retry_config())
