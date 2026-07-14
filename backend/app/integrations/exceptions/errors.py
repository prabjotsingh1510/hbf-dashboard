"""Integration SDK exception hierarchy.

Rooted at the existing :class:`~app.exceptions.ConnectorException` (Milestone 4) so SDK/transport
failures are a kind of connector error and flow through the same catch — no duplicate hierarchy.
Every SDK error carries optional HTTP context (status code, request id, method, url) for logging and
sync history.
"""

from __future__ import annotations

from typing import Any

from app.exceptions import ConnectorException


class IntegrationError(ConnectorException):
    """Base class for all Integration SDK errors (HTTP/transport level)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        request_id: str | None = None,
        method: str | None = None,
        url: str | None = None,
        detail: Any | None = None,
    ) -> None:
        self.status_code = status_code
        self.request_id = request_id
        self.method = method
        self.url = url
        super().__init__(message, detail=detail)


class AuthenticationException(IntegrationError):
    """Authentication/authorization failed (typically HTTP 401 or 403)."""


class RateLimitException(IntegrationError):
    """The platform rate-limited the request (typically HTTP 429)."""

    def __init__(self, message: str, *, retry_after: float | None = None, **kwargs: Any) -> None:
        self.retry_after = retry_after
        super().__init__(message, **kwargs)


class RetryException(IntegrationError):
    """A request kept failing and the retry budget was exhausted."""

    def __init__(self, message: str, *, attempts: int, **kwargs: Any) -> None:
        self.attempts = attempts
        super().__init__(message, **kwargs)


class TimeoutException(IntegrationError):
    """A request exceeded its timeout."""


class ResponseValidationException(IntegrationError):
    """A response could not be validated (bad JSON, unexpected/empty payload)."""
