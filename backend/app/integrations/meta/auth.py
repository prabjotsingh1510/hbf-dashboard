"""Meta Ads authentication.

The Graph API accepts the access token either as an ``access_token`` query parameter or as
``Authorization: Bearer <token>``. We use the header form and reuse the SDK's
:class:`~app.integrations.auth.bearer.BearerTokenAuth` — no bespoke HTTP or header logic. Keeping the
token out of the query string also keeps it out of URLs and logs.

Mirrors ``shopify/auth.py``: a token strategy, a header builder, token validation, and a reserved
placeholder for the future OAuth / system-user flow (which is where ``app_id`` / ``app_secret`` will
be used). No live request is made here.
"""

from __future__ import annotations

from app.integrations.auth.base import AuthStrategy, NoAuth
from app.integrations.auth.bearer import BearerTokenAuth
from app.integrations.meta.exceptions import AuthenticationError


def build_auth_headers(access_token: str | None) -> dict[str, str]:
    """Return the auth headers for a token (empty dict when no token is configured)."""
    return {"Authorization": f"Bearer {access_token}"} if access_token else {}


def validate_token(access_token: str | None) -> None:
    """Validate that an access token is present and non-empty.

    Raises :class:`AuthenticationError` if missing. Format is intentionally not enforced (Meta issues
    several token shapes — short-lived, long-lived, system-user), so test tokens are accepted.
    """
    if not access_token or not access_token.strip():
        raise AuthenticationError("Meta access token is not configured.")


def build_auth_strategy(access_token: str | None) -> AuthStrategy:
    """Return the auth strategy for the client: bearer when a token is set, no-auth otherwise.

    A missing token adds no header, so the dry run works without credentials — the same behaviour as
    ``ShopifyTokenAuth`` with an absent token.
    """
    if access_token:
        return BearerTokenAuth(access_token)
    return NoAuth()


class MetaOAuthPlaceholder(AuthStrategy):
    """Reserved seam for Meta OAuth / system-user tokens. Not implemented in this milestone."""

    def apply(self, headers: dict[str, str]) -> None:
        raise NotImplementedError(
            "Meta OAuth is a future milestone; use build_auth_strategy with an access token."
        )
