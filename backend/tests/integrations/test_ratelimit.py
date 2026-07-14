"""Tests for the token bucket and rate limiter (fake clock + sleep, no real time)."""

from __future__ import annotations

import pytest

from app.integrations import RateLimitConfig, RateLimiter, TokenBucket


def test_token_bucket_allows_burst_up_to_capacity() -> None:
    sleeps: list[float] = []
    bucket = TokenBucket(rate=1, capacity=2, clock=lambda: 0.0, sleep=sleeps.append)
    assert bucket.acquire() == 0.0
    assert bucket.acquire() == 0.0
    assert sleeps == []


def test_token_bucket_waits_when_empty() -> None:
    sleeps: list[float] = []
    bucket = TokenBucket(rate=1, capacity=2, clock=lambda: 0.0, sleep=sleeps.append)
    bucket.acquire()
    bucket.acquire()
    assert bucket.acquire() == 1.0  # empty -> wait 1 token / 1 per second
    assert sleeps == [1.0]


def test_token_bucket_refills_over_time() -> None:
    now = {"t": 0.0}
    bucket = TokenBucket(rate=2, capacity=2, clock=lambda: now["t"], sleep=lambda _s: None)
    bucket.acquire()
    bucket.acquire()  # empty
    now["t"] = 1.0  # 1s later -> +2 tokens at rate 2/s (capped at capacity 2)
    assert bucket.acquire() == 0.0


def test_token_bucket_rejects_request_larger_than_capacity() -> None:
    bucket = TokenBucket(rate=1, capacity=2)
    with pytest.raises(ValueError):
        bucket.acquire(3)


def test_rate_limiter_disabled_never_waits() -> None:
    limiter = RateLimiter(RateLimitConfig(enabled=False))
    assert limiter.acquire() == 0.0


def test_rate_limiter_enabled_uses_bucket() -> None:
    sleeps: list[float] = []
    limiter = RateLimiter(
        RateLimitConfig(enabled=True, rate=1, capacity=1),
        clock=lambda: 0.0,
        sleep=sleeps.append,
    )
    assert limiter.acquire() == 0.0  # first token free
    assert limiter.acquire() == 1.0  # then must wait
    assert sleeps == [1.0]


def test_rate_limiter_retry_after_sleeps() -> None:
    sleeps: list[float] = []
    limiter = RateLimiter(RateLimitConfig(), sleep=sleeps.append)
    limiter.wait_for_retry_after(5)
    limiter.wait_for_retry_after(0)  # no sleep for zero
    assert sleeps == [5]
