"""Tests for the SDK configuration models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.integrations import IntegrationConfig, RateLimitConfig, RetryConfig, TimeoutConfig


def test_timeout_to_httpx() -> None:
    timeout = TimeoutConfig(connect=1, read=2, write=3, pool=4).to_httpx()
    assert timeout.connect == 1
    assert timeout.read == 2


def test_retry_defaults() -> None:
    retry = RetryConfig()
    assert retry.max_retries == 3
    assert 429 in retry.retry_status_codes
    assert 503 in retry.retry_status_codes


def test_backoff_factor_must_be_positive() -> None:
    with pytest.raises(ValidationError):
        RetryConfig(backoff_factor=0)


def test_ratelimit_defaults_disabled() -> None:
    assert RateLimitConfig().enabled is False


def test_integration_config_composes_and_forbids_extra() -> None:
    config = IntegrationConfig(base_url="https://api.test")
    assert isinstance(config.retry, RetryConfig)
    assert isinstance(config.timeout, TimeoutConfig)
    assert isinstance(config.rate_limit, RateLimitConfig)
    with pytest.raises(ValidationError):
        IntegrationConfig(base_url="https://api.test", unexpected="x")  # type: ignore[call-arg]
