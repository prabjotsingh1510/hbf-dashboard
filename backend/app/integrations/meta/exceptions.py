"""Meta Ads-specific exceptions.

All root at the Integration SDK's :class:`~app.integrations.exceptions.errors.IntegrationError`
(itself a ``ConnectorException``), so Meta errors flow through the same catch points as Shopify and
every other integration — no parallel hierarchy. This mirrors ``shopify/exceptions.py`` exactly; the
only Meta-specific carrier is :class:`RateLimitError`, which also holds Meta's app-usage percentage.
"""

from __future__ import annotations

from typing import Any

from app.integrations.exceptions.errors import IntegrationError


class MetaError(IntegrationError):
    """Base class for all Meta Ads integration errors."""


class ConfigurationError(MetaError):
    """The Meta configuration is missing or invalid."""


class AuthenticationError(MetaError):
    """Meta authentication is not configured or was rejected."""


class PaginationError(MetaError):
    """A pagination cursor could not be parsed or followed."""


class InvalidResponseError(MetaError):
    """A Meta response failed validation (bad status, JSON, or payload shape)."""


class RateLimitError(MetaError):
    """Meta throttled the request (HTTP 429, or a usage-limit error code).

    Beyond ``retry_after``, Meta reports load as a percentage in ``X-App-Usage`` /
    ``X-Business-Use-Case-Usage`` rather than a fixed quota; ``app_usage_pct`` carries it when known.
    """

    def __init__(
        self,
        message: str,
        *,
        retry_after: float | None = None,
        app_usage_pct: float | None = None,
        **kwargs: Any,
    ) -> None:
        self.retry_after = retry_after
        self.app_usage_pct = app_usage_pct
        super().__init__(message, **kwargs)


class RetryLimitExceeded(MetaError):
    """A request kept failing and the retry budget was exhausted."""

    def __init__(self, message: str, *, attempts: int, **kwargs: Any) -> None:
        self.attempts = attempts
        super().__init__(message, **kwargs)
