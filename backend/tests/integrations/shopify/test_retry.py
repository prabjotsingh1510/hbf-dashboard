"""Tests for Shopify retry configuration."""

from __future__ import annotations

from app.integrations.shopify import build_shopify_retry_config, build_shopify_retry_policy
from app.integrations.shopify.retry import SHOPIFY_RETRY_STATUS_CODES


def test_retry_config_defaults() -> None:
    config = build_shopify_retry_config()
    assert config.retry_status_codes == SHOPIFY_RETRY_STATUS_CODES
    assert 429 in config.retry_status_codes
    assert 503 in config.retry_status_codes
    assert config.respect_retry_after is True
    assert config.max_retries == 5


def test_retry_config_overrides() -> None:
    config = build_shopify_retry_config(max_retries=2, backoff_factor=0.5, max_backoff=10)
    assert config.max_retries == 2
    assert config.backoff_factor == 0.5
    assert config.max_backoff == 10


def test_retry_policy() -> None:
    policy = build_shopify_retry_policy()
    assert policy.is_retryable_status(429) is True
    assert policy.is_retryable_status(503) is True
    assert policy.is_retryable_status(404) is False
