"""OAuth 2.0 placeholder strategy.

Reserves the OAuth seam without implementing a token exchange (that arrives with the connector that
needs it — e.g. Google Ads). If a valid access token is supplied it is applied as a bearer token;
otherwise :meth:`refresh` must be implemented by a subclass or a future milestone.
"""

from __future__ import annotations

from app.integrations.auth.base import AuthStrategy


class OAuth2ClientCredentialsAuth(AuthStrategy):
    """Placeholder OAuth 2.0 (client-credentials) strategy.

    Stores the client credentials and, optionally, an already-obtained access token. Token
    acquisition/refresh is intentionally not implemented here — :meth:`refresh` raises until a
    connector milestone provides the real exchange.
    """

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        token_url: str,
        scope: str | None = None,
        access_token: str | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._token_url = token_url
        self._scope = scope
        self._access_token = access_token

    def apply(self, headers: dict[str, str]) -> None:
        if self._access_token is None:
            self.refresh()
        headers["Authorization"] = f"Bearer {self._access_token}"

    def refresh(self) -> None:
        """Obtain/refresh the access token. Reserved for the connector milestone that needs OAuth."""
        raise NotImplementedError(
            "OAuth token exchange is not implemented in the Integration SDK milestone; "
            "provide an access_token or implement refresh() in a connector milestone."
        )
