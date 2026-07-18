"""Tests for MetaResponseValidator — the ``data``/``paging`` envelope and error mapping.

This is where framework-agnosticism is really exercised: Meta's envelope is nothing like Shopify's,
and the SDK underneath is the same.
"""

from __future__ import annotations

import httpx
import pytest

from app.integrations.meta.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
)
from app.integrations.meta.validator import MetaResponseValidator


def _response(status: int, json_body: object, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.Response(status, json=json_body, headers=headers or {}, request=httpx.Request("GET", "https://x"))


def test_extracts_the_data_list() -> None:
    validator = MetaResponseValidator()
    records = validator.validate_response(_response(200, {"data": [{"id": "1"}, {"id": "2"}]}))
    assert [r["id"] for r in records] == ["1", "2"]


def test_empty_data_is_allowed() -> None:
    assert MetaResponseValidator().validate_response(_response(200, {"data": []})) == []


def test_missing_data_key_is_rejected() -> None:
    with pytest.raises(InvalidResponseError, match="missing the 'data' key"):
        MetaResponseValidator().validate_response(_response(200, {"paging": {}}))


def test_data_must_be_a_list() -> None:
    with pytest.raises(InvalidResponseError, match="must be a list"):
        MetaResponseValidator().validate_response(_response(200, {"data": {"id": "1"}}))


def test_non_object_envelope_is_rejected() -> None:
    with pytest.raises(InvalidResponseError, match="object envelope"):
        MetaResponseValidator().validate_payload([1, 2, 3])


def test_error_body_becomes_invalid_response() -> None:
    body = {"error": {"message": "Bad field", "type": "OAuthException", "code": 100}}
    with pytest.raises(InvalidResponseError, match="Bad field"):
        MetaResponseValidator().validate_response(_response(200, body))


@pytest.mark.parametrize("code", [4, 17, 32, 613])
def test_rate_limit_error_codes_map_to_rate_limit(code: int) -> None:
    """Meta can throttle via an error code inside a 200 body, not just HTTP 429."""
    body = {"error": {"message": "User request limit reached", "code": code}}
    with pytest.raises(RateLimitError, match="usage limit"):
        MetaResponseValidator().validate_response(_response(200, body))


@pytest.mark.parametrize("status", [401, 403])
def test_auth_status_maps_to_auth_error(status: int) -> None:
    with pytest.raises(AuthenticationError, match="authentication failed"):
        MetaResponseValidator().validate_response(_response(status, {"error": {"message": "no"}}))


def test_http_429_maps_to_rate_limit_with_usage() -> None:
    response = _response(
        429, {"error": {"message": "slow down"}},
        headers={"Retry-After": "12", "X-App-Usage": '{"call_count": 95, "total_time": 40}'},
    )
    with pytest.raises(RateLimitError) as exc_info:
        MetaResponseValidator().validate_response(response)
    assert exc_info.value.retry_after == 12.0
    assert exc_info.value.app_usage_pct == 95.0


def test_unexpected_status_is_invalid_response() -> None:
    with pytest.raises(InvalidResponseError, match="HTTP 500"):
        MetaResponseValidator().validate_response(_response(500, {"data": []}))


def test_unparseable_body_is_invalid_response() -> None:
    response = httpx.Response(200, content=b"not json", request=httpx.Request("GET", "https://x"))
    with pytest.raises(InvalidResponseError, match="parse Meta JSON"):
        MetaResponseValidator().validate_response(response)


# --------------------------------------------------------------------------- next_cursor
def test_next_cursor_returns_the_next_url() -> None:
    data = {"data": [], "paging": {"next": "https://graph.facebook.com/v19.0/x?after=ABC"}}
    assert MetaResponseValidator.next_cursor(data) == "https://graph.facebook.com/v19.0/x?after=ABC"


def test_next_cursor_is_none_on_the_last_page() -> None:
    assert MetaResponseValidator.next_cursor({"data": [], "paging": {"cursors": {}}}) is None
    assert MetaResponseValidator.next_cursor({"data": []}) is None
    assert MetaResponseValidator.next_cursor("nonsense") is None


def test_app_usage_header_is_best_effort() -> None:
    """A malformed usage header must not break validation — it's a hint, not a control signal."""
    response = _response(429, {"error": {"message": "x"}}, headers={"X-App-Usage": "garbage"})
    with pytest.raises(RateLimitError) as exc_info:
        MetaResponseValidator().validate_response(response)
    assert exc_info.value.app_usage_pct is None
