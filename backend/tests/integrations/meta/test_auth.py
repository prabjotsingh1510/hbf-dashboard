"""Tests for Meta authentication — bearer header, token validation, OAuth placeholder."""

from __future__ import annotations

import pytest

from app.integrations.auth.base import NoAuth
from app.integrations.auth.bearer import BearerTokenAuth
from app.integrations.meta.auth import (
    MetaOAuthPlaceholder,
    build_auth_headers,
    build_auth_strategy,
    validate_token,
)
from app.integrations.meta.exceptions import AuthenticationError


def test_build_auth_headers_with_token() -> None:
    assert build_auth_headers("abc") == {"Authorization": "Bearer abc"}


def test_build_auth_headers_without_token_is_empty() -> None:
    assert build_auth_headers(None) == {}
    assert build_auth_headers("") == {}


def test_build_auth_strategy_picks_bearer_when_token_present() -> None:
    strategy = build_auth_strategy("tok")
    assert isinstance(strategy, BearerTokenAuth)
    headers: dict[str, str] = {}
    strategy.apply(headers)
    assert headers["Authorization"] == "Bearer tok"


def test_build_auth_strategy_falls_back_to_no_auth() -> None:
    """A missing token adds no header, so the dry run works without credentials."""
    strategy = build_auth_strategy(None)
    assert isinstance(strategy, NoAuth)
    headers: dict[str, str] = {}
    strategy.apply(headers)
    assert headers == {}


@pytest.mark.parametrize("bad", [None, "", "   "])
def test_validate_token_rejects_missing(bad: str | None) -> None:
    with pytest.raises(AuthenticationError, match="not configured"):
        validate_token(bad)


def test_validate_token_accepts_any_nonempty() -> None:
    validate_token("EAAB...whatever")  # no format enforced (short/long/system tokens all valid)


def test_oauth_placeholder_is_reserved() -> None:
    with pytest.raises(NotImplementedError, match="future milestone"):
        MetaOAuthPlaceholder().apply({})
