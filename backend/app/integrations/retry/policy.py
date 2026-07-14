"""Retry policy — decides whether to retry and for how long to wait."""

from __future__ import annotations

import random
from collections.abc import Callable

import httpx

from app.integrations.config import RetryConfig
from app.integrations.retry.backoff import compute_backoff

# Transport-level exceptions that are safe to retry (timeouts, connection/network errors).
RETRYABLE_EXCEPTIONS: tuple[type[Exception], ...] = (
    httpx.TimeoutException,
    httpx.TransportError,
)


class RetryPolicy:
    """Encapsulates the retry decision and backoff calculation for a :class:`RetryConfig`."""

    def __init__(self, config: RetryConfig, *, rng: Callable[[], float] = random.random) -> None:
        self._config = config
        self._rng = rng

    @property
    def config(self) -> RetryConfig:
        return self._config

    def is_retryable_status(self, status_code: int) -> bool:
        """Whether a response status warrants a retry."""
        return status_code in self._config.retry_status_codes

    def is_retryable_exception(self, exc: BaseException) -> bool:
        """Whether a transport exception warrants a retry."""
        return isinstance(exc, RETRYABLE_EXCEPTIONS)

    def has_attempts_left(self, attempt: int) -> bool:
        """Whether another attempt is allowed after ``attempt`` (1-based) just failed."""
        return attempt <= self._config.max_retries

    def compute_delay(self, attempt: int, *, retry_after: float | None = None) -> float:
        """Backoff delay before the next attempt."""
        return compute_backoff(attempt, self._config, retry_after=retry_after, rng=self._rng)
