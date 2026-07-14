"""Redaction helpers so secrets never reach the logs."""

from __future__ import annotations

from collections.abc import Mapping

# Header names whose values must never be logged in the clear.
_SENSITIVE_HEADERS = frozenset(
    {"authorization", "proxy-authorization", "x-api-key", "api-key", "cookie", "set-cookie"}
)
_REDACTED = "***REDACTED***"


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Return a copy of ``headers`` with sensitive values masked, safe for structured logging."""
    return {
        key: (_REDACTED if key.lower() in _SENSITIVE_HEADERS else value)
        for key, value in headers.items()
    }
