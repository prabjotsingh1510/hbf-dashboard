"""Tests for the Shopify response validator."""

from __future__ import annotations

import httpx
import pytest

from app.integrations.shopify import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
    ShopifyResponseValidator,
)


def _response(status: int, *, json_body: object = None, headers: dict[str, str] | None = None) -> httpx.Response:
    request = httpx.Request("GET", "https://my-store.myshopify.com/admin/api/2024-01/orders.json")
    if json_body is not None:
        return httpx.Response(status, json=json_body, request=request, headers=headers or {})
    return httpx.Response(status, request=request, headers=headers or {})


def test_validate_payload_success() -> None:
    validator = ShopifyResponseValidator()
    assert validator.validate_payload({"orders": [1, 2]}, root_key="orders") == [1, 2]


def test_validate_payload_error_body() -> None:
    with pytest.raises(InvalidResponseError):
        ShopifyResponseValidator().validate_payload({"errors": "Not Found"}, root_key="orders")


def test_validate_payload_not_object() -> None:
    with pytest.raises(InvalidResponseError):
        ShopifyResponseValidator().validate_payload([1, 2], root_key="orders")


def test_validate_payload_missing_key() -> None:
    with pytest.raises(InvalidResponseError):
        ShopifyResponseValidator().validate_payload({"products": []}, root_key="orders")


def test_validate_payload_not_a_list() -> None:
    with pytest.raises(InvalidResponseError):
        ShopifyResponseValidator().validate_payload({"orders": "nope"}, root_key="orders")


def test_validate_response_success() -> None:
    validator = ShopifyResponseValidator()
    records = validator.validate_response(_response(200, json_body={"orders": [1]}), root_key="orders")
    assert records == [1]


def test_validate_response_401() -> None:
    with pytest.raises(AuthenticationError):
        ShopifyResponseValidator().validate_response(_response(401), root_key="orders")


def test_validate_response_429() -> None:
    with pytest.raises(RateLimitError) as exc_info:
        ShopifyResponseValidator().validate_response(
            _response(429, headers={"Retry-After": "3"}), root_key="orders"
        )
    assert exc_info.value.retry_after == 3.0


def test_validate_response_500() -> None:
    with pytest.raises(InvalidResponseError):
        ShopifyResponseValidator().validate_response(_response(500), root_key="orders")


def test_validate_response_empty_body() -> None:
    with pytest.raises(InvalidResponseError):
        ShopifyResponseValidator().validate_response(_response(200), root_key="orders")
