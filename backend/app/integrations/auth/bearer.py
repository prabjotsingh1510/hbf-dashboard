"""Bearer-token authentication."""

from __future__ import annotations

from app.integrations.auth.base import AuthStrategy


class BearerTokenAuth(AuthStrategy):
    """Send ``Authorization: Bearer <token>``."""

    def __init__(self, token: str) -> None:
        self._token = token

    def apply(self, headers: dict[str, str]) -> None:
        headers["Authorization"] = f"Bearer {self._token}"
