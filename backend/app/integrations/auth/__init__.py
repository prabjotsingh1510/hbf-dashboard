"""Authentication strategies for the Integration SDK."""

from app.integrations.auth.api_key import ApiKeyAuth
from app.integrations.auth.base import AuthStrategy, NoAuth
from app.integrations.auth.bearer import BearerTokenAuth
from app.integrations.auth.header import HeaderAuth
from app.integrations.auth.oauth import OAuth2ClientCredentialsAuth

__all__ = [
    "ApiKeyAuth",
    "AuthStrategy",
    "BearerTokenAuth",
    "HeaderAuth",
    "NoAuth",
    "OAuth2ClientCredentialsAuth",
]
