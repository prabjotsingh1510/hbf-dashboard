"""Rate limiter used by the HTTP client.

Wraps a :class:`TokenBucket` (when enabled) and provides the sleep strategy for honoring a server
``Retry-After``. Subclass and override :meth:`acquire` for platform-specific limiting (e.g. Shopify's
leaky-bucket call limit) without changing the client.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from app.integrations.config import RateLimitConfig
from app.integrations.ratelimit.token_bucket import TokenBucket


class RateLimiter:
    """Client-side rate limiting + retry-after sleep strategy."""

    def __init__(
        self,
        config: RateLimitConfig,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._sleep = sleep
        self._bucket: TokenBucket | None = (
            TokenBucket(config.rate, config.capacity, clock=clock, sleep=sleep)
            if config.enabled
            else None
        )

    def acquire(self, tokens: int = 1) -> float:
        """Block until ``tokens`` are available (no-op when limiting is disabled)."""
        if self._bucket is None:
            return 0.0
        return self._bucket.acquire(tokens)

    def wait_for_retry_after(self, seconds: float) -> None:
        """Sleep for a server-requested ``Retry-After`` interval."""
        if seconds > 0:
            self._sleep(seconds)
