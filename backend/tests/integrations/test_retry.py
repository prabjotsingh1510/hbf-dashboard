"""Tests for the retry policy and backoff calculation."""

from __future__ import annotations

import httpx

from app.integrations import RetryConfig, RetryPolicy, compute_backoff


def test_backoff_grows_exponentially_without_jitter() -> None:
    config = RetryConfig(backoff_factor=0.5, jitter=False, max_backoff=100)
    assert compute_backoff(1, config) == 0.5   # 0.5 * 2**0
    assert compute_backoff(2, config) == 1.0   # 0.5 * 2**1
    assert compute_backoff(3, config) == 2.0   # 0.5 * 2**2


def test_backoff_is_capped() -> None:
    config = RetryConfig(backoff_factor=10, jitter=False, max_backoff=15)
    assert compute_backoff(5, config) == 15  # 10 * 2**4 = 160 -> capped at 15


def test_backoff_full_jitter_uses_rng() -> None:
    config = RetryConfig(backoff_factor=1, jitter=True, max_backoff=100)
    # rng returns 0.5 -> half of the capped delay (2.0 at attempt 2)
    assert compute_backoff(2, config, rng=lambda: 0.5) == 1.0


def test_retry_after_overrides_backoff_and_is_capped() -> None:
    config = RetryConfig(backoff_factor=1, jitter=False, max_backoff=10, respect_retry_after=True)
    assert compute_backoff(1, config, retry_after=3) == 3
    assert compute_backoff(1, config, retry_after=999) == 10  # capped at max_backoff


def test_policy_retryable_status_and_exception() -> None:
    policy = RetryPolicy(RetryConfig())
    assert policy.is_retryable_status(503) is True
    assert policy.is_retryable_status(404) is False
    assert policy.is_retryable_exception(httpx.ConnectError("x")) is True
    assert policy.is_retryable_exception(ValueError("x")) is False


def test_policy_has_attempts_left() -> None:
    policy = RetryPolicy(RetryConfig(max_retries=2))
    assert policy.has_attempts_left(1) is True   # after attempt 1, retry allowed
    assert policy.has_attempts_left(2) is True   # after attempt 2, retry allowed
    assert policy.has_attempts_left(3) is False  # after attempt 3 (1 + 2 retries), stop
