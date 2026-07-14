"""Translate HTTP responses and transport exceptions into SDK errors."""

from __future__ import annotations

import email.utils
from datetime import UTC, datetime

import httpx

from app.integrations.exceptions.errors import (
    AuthenticationException,
    IntegrationError,
    RateLimitException,
)


def parse_retry_after(response: httpx.Response) -> float | None:
    """Parse a ``Retry-After`` header (delta-seconds or an HTTP-date) into seconds, or ``None``."""
    value = response.headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - datetime.now(UTC)).total_seconds())


def translate_http_error(
    response: httpx.Response, *, request_id: str | None = None
) -> IntegrationError:
    """Map a non-2xx response to the most specific :class:`IntegrationError`."""
    code = response.status_code
    method = response.request.method if response.request is not None else None
    url = str(response.request.url) if response.request is not None else None
    if code in (401, 403):
        return AuthenticationException(
            f"Authentication failed (HTTP {code}).",
            status_code=code,
            request_id=request_id,
            method=method,
            url=url,
        )
    if code == 429:
        return RateLimitException(
            f"Rate limited (HTTP {code}).",
            retry_after=parse_retry_after(response),
            status_code=code,
            request_id=request_id,
            method=method,
            url=url,
        )
    return IntegrationError(
        f"HTTP {code} error.",
        status_code=code,
        request_id=request_id,
        method=method,
        url=url,
    )
