"""Shopify-specific exceptions.

All root at the Integration SDK's :class:`~app.integrations.exceptions.errors.IntegrationError`
(which itself is a ``ConnectorException``), so Shopify errors flow through the same catch points as
every other integration — no parallel hierarchy.
"""

from __future__ import annotations

from typing import Any

from app.integrations.exceptions.errors import IntegrationError


class ShopifyError(IntegrationError):
    """Base class for all Shopify integration errors."""


class ConfigurationError(ShopifyError):
    """The Shopify configuration is missing or invalid."""


class AuthenticationError(ShopifyError):
    """Shopify authentication is not configured or was rejected."""


class PaginationError(ShopifyError):
    """A pagination link or cursor could not be parsed or followed."""


class InvalidResponseError(ShopifyError):
    """A Shopify response failed validation (bad status, JSON, headers, or payload shape)."""


class RateLimitError(ShopifyError):
    """Shopify rate-limited the request (HTTP 429)."""

    def __init__(self, message: str, *, retry_after: float | None = None, **kwargs: Any) -> None:
        self.retry_after = retry_after
        super().__init__(message, **kwargs)


class RetryLimitExceeded(ShopifyError):
    """A request kept failing and the retry budget was exhausted."""

    def __init__(self, message: str, *, attempts: int, **kwargs: Any) -> None:
        self.attempts = attempts
        super().__init__(message, **kwargs)
