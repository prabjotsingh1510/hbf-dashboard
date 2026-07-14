"""Tests for HTTP error translation and Retry-After parsing."""

from __future__ import annotations

import httpx

from app.integrations import AuthenticationException, IntegrationError, RateLimitException
from app.integrations.exceptions.translation import parse_retry_after, translate_http_error


def _response(status: int, *, headers: dict[str, str] | None = None) -> httpx.Response:
    request = httpx.Request("GET", "https://api.test/resource")
    return httpx.Response(status, headers=headers or {}, request=request)


def test_parse_retry_after_numeric() -> None:
    assert parse_retry_after(_response(429, headers={"Retry-After": "5"})) == 5.0


def test_parse_retry_after_missing() -> None:
    assert parse_retry_after(_response(429)) is None


def test_parse_retry_after_invalid() -> None:
    assert parse_retry_after(_response(429, headers={"Retry-After": "not-a-date"})) is None


def test_parse_retry_after_http_date() -> None:
    result = parse_retry_after(
        _response(429, headers={"Retry-After": "Wed, 21 Oct 2099 07:28:00 GMT"})
    )
    assert result is not None and result > 0


def test_translate_401_403_to_authentication() -> None:
    assert isinstance(translate_http_error(_response(401)), AuthenticationException)
    assert isinstance(translate_http_error(_response(403)), AuthenticationException)


def test_translate_429_to_rate_limit_with_retry_after() -> None:
    error = translate_http_error(_response(429, headers={"Retry-After": "2"}))
    assert isinstance(error, RateLimitException)
    assert error.retry_after == 2.0


def test_translate_500_to_generic_integration_error() -> None:
    error = translate_http_error(_response(500))
    assert type(error) is IntegrationError
    assert error.status_code == 500
