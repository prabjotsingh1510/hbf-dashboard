"""Tests for ShopifyClient (MockTransport only)."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from app.integrations.shopify import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
    RetryLimitExceeded,
    ShopifyClient,
    ShopifyConfig,
    ShopifyEndpoints,
)
from app.integrations.shopify.auth import ACCESS_TOKEN_HEADER
from app.integrations.shopify.retry import build_shopify_retry_config

MakeClient = Callable[..., ShopifyClient]
ConfigFactory = Callable[..., ShopifyConfig]

_ORDERS = ShopifyEndpoints("2024-01").orders


def test_get_success(make_shopify_client: MakeClient) -> None:
    client = make_shopify_client(lambda request: httpx.Response(200, json={"orders": [{"id": 1}]}))
    response = client.get(_ORDERS)
    assert response.status_code == 200
    assert response.json() == {"orders": [{"id": 1}]}


def test_sends_access_token_header(make_shopify_client: MakeClient) -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["token"] = request.headers.get(ACCESS_TOKEN_HEADER, "")
        return httpx.Response(200, json={"orders": []})

    make_shopify_client(handler).get(_ORDERS)
    assert seen["token"] == "shpat_test"


def test_get_records(make_shopify_client: MakeClient) -> None:
    client = make_shopify_client(lambda request: httpx.Response(200, json={"orders": [1, 2]}))
    assert client.get_records(_ORDERS, root_key="orders") == [1, 2]


def test_get_records_missing_key_raises(make_shopify_client: MakeClient) -> None:
    client = make_shopify_client(lambda request: httpx.Response(200, json={"nope": []}))
    with pytest.raises(InvalidResponseError):
        client.get_records(_ORDERS, root_key="orders")


def test_401_raises_authentication_error(make_shopify_client: MakeClient) -> None:
    client = make_shopify_client(lambda request: httpx.Response(401))
    with pytest.raises(AuthenticationError):
        client.get(_ORDERS)


def test_429_exhausted_raises_rate_limit_error(
    make_shopify_client: MakeClient, config_factory: ConfigFactory
) -> None:
    config = config_factory(retry=build_shopify_retry_config(max_retries=1, backoff_factor=0.01))
    client = make_shopify_client(lambda request: httpx.Response(429), config=config)
    with pytest.raises(RateLimitError):
        client.get(_ORDERS)


def test_503_exhausted_raises_retry_limit_exceeded(
    make_shopify_client: MakeClient, config_factory: ConfigFactory
) -> None:
    config = config_factory(retry=build_shopify_retry_config(max_retries=2, backoff_factor=0.01))
    client = make_shopify_client(lambda request: httpx.Response(503), config=config)
    with pytest.raises(RetryLimitExceeded) as exc_info:
        client.get(_ORDERS)
    assert exc_info.value.attempts == 3


def test_404_raises_invalid_response_error(make_shopify_client: MakeClient) -> None:
    client = make_shopify_client(lambda request: httpx.Response(404))
    with pytest.raises(InvalidResponseError) as exc_info:
        client.get(_ORDERS)
    assert exc_info.value.status_code == 404


def test_context_manager(make_shopify_client: MakeClient) -> None:
    with make_shopify_client(lambda request: httpx.Response(200, json={"orders": []})) as client:
        assert client.get(_ORDERS).status_code == 200
