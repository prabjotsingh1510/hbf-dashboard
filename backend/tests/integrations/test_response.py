"""Tests for response validation and JSON parsing."""

from __future__ import annotations

import httpx
import pytest

from app.integrations import IntegrationError, ResponseValidationException, ResponseValidator


def _response(status: int, *, content: bytes | None = None, json_body: object = None) -> httpx.Response:
    request = httpx.Request("GET", "https://api.test/x")
    if json_body is not None:
        return httpx.Response(status, json=json_body, request=request)
    return httpx.Response(status, content=content or b"", request=request)


def test_validate_status_passes_for_2xx() -> None:
    ResponseValidator().validate_status(_response(200, json_body={"ok": True}))


def test_validate_status_raises_for_non_2xx() -> None:
    with pytest.raises(IntegrationError):
        ResponseValidator().validate_status(_response(404))


def test_parse_json_returns_body() -> None:
    assert ResponseValidator().parse_json(_response(200, json_body={"a": 1})) == {"a": 1}


def test_parse_json_empty_returns_none_by_default() -> None:
    assert ResponseValidator().parse_json(_response(200, content=b"")) is None


def test_parse_json_empty_raises_when_not_allowed() -> None:
    with pytest.raises(ResponseValidationException):
        ResponseValidator(allow_empty=False).parse_json(_response(200, content=b""))


def test_parse_json_invalid_raises() -> None:
    with pytest.raises(ResponseValidationException):
        ResponseValidator().parse_json(_response(200, content=b"{not json"))
