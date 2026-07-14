"""Shopify authentication.

Shopify's Admin API authenticates with an access token in the ``X-Shopify-Access-Token`` header (a
token/bearer-style scheme using Shopify's own header rather than ``Authorization: Bearer``). This
module provides that strategy, a header builder, token validation, and a placeholder for the future
OAuth flow. No live request is ever made here.
"""

from __future__ import annotations

from app.integrations.auth.base import AuthStrategy
from app.integrations.shopify.exceptions import AuthenticationError

#: The header Shopify expects the Admin API access token in.
ACCESS_TOKEN_HEADER = "X-Shopify-Access-Token"


def build_auth_headers(access_token: str | None) -> dict[str, str]:
    """Return the auth headers for a token (empty dict when no token is configured)."""
    return {ACCESS_TOKEN_HEADER: access_token} if access_token else {}


def validate_token(access_token: str | None) -> None:
    """Validate that an access token is present and non-empty.

    Raises :class:`AuthenticationError` if missing. Format is intentionally not enforced (Shopify has
    several valid prefixes such as ``shpat_``/``shpca_``), so test tokens are accepted.
    """
    if not access_token or not access_token.strip():
        raise AuthenticationError("Shopify access token is not configured.")


class ShopifyTokenAuth(AuthStrategy):
    """Applies the Shopify access token header. A missing token adds no header (dry-run friendly)."""

    def __init__(self, access_token: str | None) -> None:
        self._access_token = access_token

    def apply(self, headers: dict[str, str]) -> None:
        headers.update(build_auth_headers(self._access_token))


class ShopifyOAuthPlaceholder(AuthStrategy):
    """Reserved seam for Shopify OAuth (public apps). Not implemented in this milestone."""

    def apply(self, headers: dict[str, str]) -> None:
        raise NotImplementedError(
            "Shopify OAuth is a future milestone; use ShopifyTokenAuth with an access token."
        )
