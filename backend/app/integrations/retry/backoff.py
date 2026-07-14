"""Exponential backoff with optional full jitter."""

from __future__ import annotations

import random
from collections.abc import Callable

from app.integrations.config import RetryConfig


def compute_backoff(
    attempt: int,
    config: RetryConfig,
    *,
    retry_after: float | None = None,
    rng: Callable[[], float] = random.random,
) -> float:
    """Return the delay (seconds) before retry ``attempt`` (1-based).

    A server ``Retry-After`` wins when present and honored. Otherwise the delay grows exponentially
    (``backoff_factor * 2**(attempt-1)``), is capped at ``max_backoff``, and — with jitter enabled —
    is spread uniformly in ``[0, capped)`` (full jitter) to avoid thundering-herd retries. ``rng`` is
    injectable so tests can make jitter deterministic.
    """
    if retry_after is not None and config.respect_retry_after:
        return min(retry_after, config.max_backoff)
    base = config.backoff_factor * (2.0 ** (attempt - 1))
    capped = min(base, config.max_backoff)
    if config.jitter:
        return rng() * capped
    return capped
