"""Tests for Shopify cursor pagination."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from app.integrations.shopify import (
    PaginationError,
    ShopifyClient,
    ShopifyCursorPaginator,
    ShopifyEndpoints,
    parse_next_link,
)

MakeClient = Callable[..., ShopifyClient]
_ORDERS = ShopifyEndpoints("2024-01").orders
_STORE = "https://my-store.myshopify.com/admin/api/2024-01/orders.json"


def test_parse_next_link() -> None:
    assert parse_next_link(f'<{_STORE}?page_info=A>; rel="next"') == f"{_STORE}?page_info=A"
    assert parse_next_link('<x>; rel="previous"') is None
    assert parse_next_link(None) is None
    assert parse_next_link("") is None


def test_pages_follows_link(make_shopify_client: MakeClient) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                200, json={"orders": [1, 2]}, headers={"Link": f'<{_STORE}?page_info=P2>; rel="next"'}
            )
        return httpx.Response(200, json={"orders": [3]})

    client = make_shopify_client(handler)
    paginator = ShopifyCursorPaginator(client)
    assert len(list(paginator.pages(_ORDERS))) == 2


def test_records_flattens_pages(make_shopify_client: MakeClient) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(
                200, json={"orders": [1, 2]}, headers={"Link": f'<{_STORE}?page_info=P2>; rel="next"'}
            )
        return httpx.Response(200, json={"orders": [3]})

    client = make_shopify_client(handler)
    paginator = ShopifyCursorPaginator(client)
    assert list(paginator.records(_ORDERS, root_key="orders")) == [1, 2, 3]


def test_max_pages_caps(make_shopify_client: MakeClient) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(
            200,
            json={"orders": [calls["n"]]},
            headers={"Link": f'<{_STORE}?page_info=P{calls["n"]}>; rel="next"'},
        )

    client = make_shopify_client(handler)
    paginator = ShopifyCursorPaginator(client, max_pages=3)
    assert len(list(paginator.pages(_ORDERS))) == 3


def test_non_advancing_raises(make_shopify_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"orders": [1]}, headers={"Link": f'<{_STORE}?page_info=SAME>; rel="next"'}
        )

    client = make_shopify_client(handler)
    paginator = ShopifyCursorPaginator(client)
    with pytest.raises(PaginationError):
        list(paginator.pages(_ORDERS))


def test_simulate_pages() -> None:
    pages = list(ShopifyCursorPaginator.simulate_pages([1, 2, 3, 4, 5], page_size=2))
    assert pages == [[1, 2], [3, 4], [5]]


def test_simulate_pages_bad_size() -> None:
    with pytest.raises(PaginationError):
        list(ShopifyCursorPaginator.simulate_pages([1], page_size=0))
