"""Static header authentication (arbitrary fixed headers)."""

from __future__ import annotations

from collections.abc import Mapping

from app.integrations.auth.base import AuthStrategy


class HeaderAuth(AuthStrategy):
    """Attach a fixed set of headers to every request (generic header auth)."""

    def __init__(self, headers: Mapping[str, str]) -> None:
        self._headers = dict(headers)

    def apply(self, headers: dict[str, str]) -> None:
        headers.update(self._headers)
