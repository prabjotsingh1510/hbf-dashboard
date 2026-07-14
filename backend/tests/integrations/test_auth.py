"""Tests for authentication strategies."""

from __future__ import annotations

import pytest

from app.integrations import (
    ApiKeyAuth,
    BearerTokenAuth,
    HeaderAuth,
    NoAuth,
    OAuth2ClientCredentialsAuth,
)


def test_api_key_auth_default_header() -> None:
    headers: dict[str, str] = {}
    ApiKeyAuth("secret").apply(headers)
    assert headers == {"X-API-Key": "secret"}


def test_api_key_auth_custom_header() -> None:
    headers: dict[str, str] = {}
    ApiKeyAuth("secret", header_name="X-Shopify-Access-Token").apply(headers)
    assert headers["X-Shopify-Access-Token"] == "secret"


def test_bearer_token_auth() -> None:
    headers: dict[str, str] = {}
    BearerTokenAuth("tok").apply(headers)
    assert headers["Authorization"] == "Bearer tok"


def test_header_auth() -> None:
    headers: dict[str, str] = {}
    HeaderAuth({"X-A": "1", "X-B": "2"}).apply(headers)
    assert headers == {"X-A": "1", "X-B": "2"}


def test_no_auth_is_noop() -> None:
    headers: dict[str, str] = {"X": "1"}
    NoAuth().apply(headers)
    assert headers == {"X": "1"}


def test_oauth_applies_existing_token() -> None:
    headers: dict[str, str] = {}
    auth = OAuth2ClientCredentialsAuth(
        client_id="id", client_secret="sec", token_url="https://t", access_token="abc"
    )
    auth.apply(headers)
    assert headers["Authorization"] == "Bearer abc"


def test_oauth_without_token_raises_not_implemented() -> None:
    auth = OAuth2ClientCredentialsAuth(client_id="id", client_secret="sec", token_url="https://t")
    with pytest.raises(NotImplementedError):
        auth.apply({})
    with pytest.raises(NotImplementedError):
        auth.refresh()
