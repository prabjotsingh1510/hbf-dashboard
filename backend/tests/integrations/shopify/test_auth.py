"""Tests for Shopify authentication."""

from __future__ import annotations

import pytest

from app.integrations.shopify import (
    AuthenticationError,
    ShopifyOAuthPlaceholder,
    ShopifyTokenAuth,
    build_auth_headers,
    validate_token,
)
from app.integrations.shopify.auth import ACCESS_TOKEN_HEADER


def test_token_auth_applies_header() -> None:
    headers: dict[str, str] = {}
    ShopifyTokenAuth("shpat_abc").apply(headers)
    assert headers[ACCESS_TOKEN_HEADER] == "shpat_abc"


def test_token_auth_no_header_without_token() -> None:
    headers: dict[str, str] = {}
    ShopifyTokenAuth(None).apply(headers)
    assert headers == {}


def test_build_auth_headers() -> None:
    assert build_auth_headers("t") == {ACCESS_TOKEN_HEADER: "t"}
    assert build_auth_headers(None) == {}
    assert build_auth_headers("") == {}


def test_validate_token() -> None:
    validate_token("shpat_abc")  # no error
    with pytest.raises(AuthenticationError):
        validate_token(None)
    with pytest.raises(AuthenticationError):
        validate_token("   ")


def test_oauth_placeholder_raises() -> None:
    with pytest.raises(NotImplementedError):
        ShopifyOAuthPlaceholder().apply({})
