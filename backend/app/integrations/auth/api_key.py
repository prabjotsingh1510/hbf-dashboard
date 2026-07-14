"""API-key authentication (key sent in a header)."""

from __future__ import annotations

from app.integrations.auth.base import AuthStrategy


class ApiKeyAuth(AuthStrategy):
    """Send an API key in a header (default ``X-API-Key``)."""

    def __init__(self, api_key: str, *, header_name: str = "X-API-Key") -> None:
        self._api_key = api_key
        self._header_name = header_name

    def apply(self, headers: dict[str, str]) -> None:
        headers[self._header_name] = self._api_key
