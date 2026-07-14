"""Authentication strategy interface.

An auth strategy mutates the outgoing request headers. The HTTP client calls :meth:`apply` on every
request, so token-refresh logic (future OAuth) can hook in here without the client knowing the scheme.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class AuthStrategy(ABC):
    """Base class for all authentication strategies."""

    @abstractmethod
    def apply(self, headers: dict[str, str]) -> None:
        """Mutate ``headers`` in place to authenticate the request."""


class NoAuth(AuthStrategy):
    """No authentication (public endpoints / tests)."""

    def apply(self, headers: dict[str, str]) -> None:
        return None
