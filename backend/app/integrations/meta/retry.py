"""Meta Ads retry configuration.

The retry *mechanism* (loop, backoff, jitter, Retry-After handling, metrics, logging) lives in the
Integration SDK (``BaseHTTPClient`` + ``RetryPolicy``). This module only supplies Meta-tuned defaults,
so nothing is reimplemented — the exact division of labour as ``shopify/retry.py``.

Meta signals overload with HTTP 429 and with 5xx; it also returns rate-limit *error codes* (4, 17, 32,
613) inside a 200/400 body, but those are surfaced by the validator as typed errors rather than
retried blindly here.
"""

from __future__ import annotations

from app.integrations.config import RetryConfig
from app.integrations.retry.policy import RetryPolicy

#: Meta retries throttling (429) and transient server errors (5xx).
META_RETRY_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})


def build_meta_retry_config(
    *, max_retries: int = 5, backoff_factor: float = 1.0, max_backoff: float = 60.0
) -> RetryConfig:
    """Build a :class:`RetryConfig` with Meta defaults (429 + 5xx, exp backoff, honor Retry-After)."""
    return RetryConfig(
        max_retries=max_retries,
        backoff_factor=backoff_factor,
        max_backoff=max_backoff,
        jitter=True,
        respect_retry_after=True,
        retry_status_codes=META_RETRY_STATUS_CODES,
    )


def build_meta_retry_policy(config: RetryConfig | None = None) -> RetryPolicy:
    """Build a :class:`RetryPolicy` from a Meta retry config (defaults applied if omitted)."""
    return RetryPolicy(config or build_meta_retry_config())
