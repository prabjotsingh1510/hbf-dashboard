"""A token-bucket rate limiter.

Tokens refill continuously at ``rate`` per second up to ``capacity`` (the burst size). ``acquire``
consumes tokens, sleeping only when the bucket is empty. The clock and sleep are injectable so the
bucket is fully testable without real time passing.
"""

from __future__ import annotations

import time
from collections.abc import Callable


class TokenBucket:
    """A thread-unsafe token bucket (one bucket per client instance)."""

    def __init__(
        self,
        rate: float,
        capacity: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if rate <= 0:
            raise ValueError("rate must be > 0")
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self._rate = rate
        self._capacity = float(capacity)
        self._tokens = float(capacity)
        self._clock = clock
        self._sleep = sleep
        self._last = clock()

    def _refill(self) -> None:
        now = self._clock()
        elapsed = now - self._last
        self._last = now
        if elapsed > 0:
            self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)

    def acquire(self, tokens: int = 1) -> float:
        """Consume ``tokens``, sleeping if necessary. Returns the seconds spent waiting."""
        if tokens > self._capacity:
            raise ValueError(f"cannot acquire {tokens} tokens from a bucket of capacity {self._capacity}")
        self._refill()
        if self._tokens >= tokens:
            self._tokens -= tokens
            return 0.0
        wait = (tokens - self._tokens) / self._rate
        self._sleep(wait)
        # After waiting exactly long enough, the requested tokens are available and consumed.
        self._tokens = 0.0
        self._last = self._clock()
        return wait
