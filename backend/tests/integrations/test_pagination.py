"""Tests for the pagination strategies (driven through a MockTransport client)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

from app.integrations import CursorPaginator, OffsetPaginator, PageNumberPaginator
from tests.integrations.conftest import MakeClient


def _items(response: httpx.Response) -> Sequence[Any]:
    body = response.json()
    return list(body.get("items", []))


def test_cursor_pagination_follows_cursor(make_client: MakeClient) -> None:
    # Three pages: cursors "" -> "c1" -> "c2" -> (none)
    pages = {
        "": {"items": [1, 2], "next": "c1"},
        "c1": {"items": [3, 4], "next": "c2"},
        "c2": {"items": [5], "next": None},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        cursor = request.url.params.get("cursor", "")
        return httpx.Response(200, json=pages[cursor])

    client = make_client(handler)
    paginator = CursorPaginator(extract_next_cursor=lambda r: r.json().get("next"))
    collected = list(paginator.items(client, "GET", "/x", extract_items=_items))
    assert collected == [1, 2, 3, 4, 5]
    assert client.metrics.pages_retrieved == 3


def test_offset_pagination_stops_on_short_page(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params.get("offset", "0"))
        limit = int(request.url.params.get("limit", "2"))
        data = list(range(offset, min(offset + limit, 5)))  # 5 items total
        return httpx.Response(200, json={"items": data})

    client = make_client(handler)
    paginator = OffsetPaginator(extract_items=_items, page_size=2)
    collected = list(paginator.items(client, "GET", "/x", extract_items=_items))
    assert collected == [0, 1, 2, 3, 4]
    assert client.metrics.pages_retrieved == 3  # [0,1] [2,3] [4] -> stop on short page


def test_page_number_pagination(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        page = int(request.url.params.get("page", "1"))
        size = int(request.url.params.get("page_size", "2"))
        start = (page - 1) * size
        data = list(range(start, min(start + size, 3)))  # 3 items total
        return httpx.Response(200, json={"items": data})

    client = make_client(handler)
    paginator = PageNumberPaginator(extract_items=_items, page_size=2)
    collected = list(paginator.items(client, "GET", "/x", extract_items=_items))
    assert collected == [0, 1, 2]
    assert client.metrics.pages_retrieved == 2


def test_cursor_pagination_respects_max_pages(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": [1], "next": "always"})  # infinite without a cap

    client = make_client(handler)
    paginator = CursorPaginator(extract_next_cursor=lambda r: r.json().get("next"), max_pages=3)
    pages = list(paginator.pages(client, "GET", "/x"))
    assert len(pages) == 3
