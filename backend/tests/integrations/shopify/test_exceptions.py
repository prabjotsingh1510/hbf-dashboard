"""Tests for the Shopify exception hierarchy."""

from __future__ import annotations

from app.integrations.exceptions.errors import IntegrationError
from app.integrations.shopify import (
    AuthenticationError,
    ConfigurationError,
    InvalidResponseError,
    PaginationError,
    RateLimitError,
    RetryLimitExceeded,
    ShopifyError,
)


def test_all_root_at_integration_error() -> None:
    for exc_type in (
        ShopifyError,
        ConfigurationError,
        AuthenticationError,
        PaginationError,
        InvalidResponseError,
        RateLimitError,
        RetryLimitExceeded,
    ):
        assert issubclass(exc_type, ShopifyError)
        assert issubclass(exc_type, IntegrationError)


def test_rate_limit_error_carries_retry_after() -> None:
    error = RateLimitError("limited", retry_after=5.0, status_code=429)
    assert error.retry_after == 5.0
    assert error.status_code == 429


def test_retry_limit_exceeded_carries_attempts() -> None:
    error = RetryLimitExceeded("gave up", attempts=4)
    assert error.attempts == 4
