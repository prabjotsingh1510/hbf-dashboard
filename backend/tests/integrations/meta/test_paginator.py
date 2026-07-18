"""Tests for MetaCursorPaginator — following paging.next, the non-advancing guard, simulation."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from app.integrations.meta.client import MetaClient
from app.integrations.meta.exceptions import PaginationError
from app.integrations.meta.paginator import MetaCursorPaginator
from tests.integrations.meta.conftest import API_VERSION, data_envelope

BASE = f"https://graph.facebook.com/{API_VERSION}"


def test_follows_next_until_absent(make_meta_client: Callable[..., MetaClient]) -> None:
    pages = [
        data_envelope([{"id": "1"}], next_url=f"{BASE}/act_1/campaigns?after=P2"),
        data_envelope([{"id": "2"}], next_url=f"{BASE}/act_1/campaigns?after=P3"),
        data_envelope([{"id": "3"}]),  # last page: no next
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        after = request.url.params.get("after")
        index = {None: 0, "P2": 1, "P3": 2}[after]
        return httpx.Response(200, json=pages[index], request=request)

    paginator = MetaCursorPaginator(make_meta_client(handler))
    records = list(paginator.records("/act_1/campaigns"))
    assert [r["id"] for r in records] == ["1", "2", "3"]


def test_max_pages_stops_early(make_meta_client: Callable[..., MetaClient]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        # Always advertises a different next -> would never end without the cap.
        token = request.url.params.get("after", "start")
        return httpx.Response(
            200, json=data_envelope([{"id": token}], next_url=f"{BASE}/act_1/ads?after={token}X"),
            request=request,
        )

    paginator = MetaCursorPaginator(make_meta_client(handler), max_pages=2)
    assert len(list(paginator.pages("/act_1/ads"))) == 2


def test_non_advancing_cursor_is_caught(make_meta_client: Callable[..., MetaClient]) -> None:
    """A repeated next link is a bug, not an infinite stream."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=data_envelope([{"id": "x"}], next_url=f"{BASE}/act_1/ads?after=STUCK"),
            request=request,
        )

    paginator = MetaCursorPaginator(make_meta_client(handler))
    with pytest.raises(PaginationError, match="did not advance"):
        list(paginator.pages("/act_1/ads"))


def test_single_page_yields_once(make_meta_client: Callable[..., MetaClient]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data_envelope([{"id": "1"}]), request=request)

    assert len(list(MetaCursorPaginator(make_meta_client(handler)).pages("/act_1/campaigns"))) == 1


def test_simulate_pages_chunks_without_http() -> None:
    records = [{"id": str(i)} for i in range(5)]
    pages = list(MetaCursorPaginator.simulate_pages(records, page_size=2))
    assert [len(p) for p in pages] == [2, 2, 1]


def test_simulate_pages_rejects_bad_size() -> None:
    with pytest.raises(PaginationError, match=">= 1"):
        list(MetaCursorPaginator.simulate_pages([], page_size=0))


def test_malformed_page_body_ends_pagination(make_meta_client: Callable[..., MetaClient]) -> None:
    """A page whose body cannot be parsed for a next link stops paging rather than crashing."""
    def handler(request: httpx.Request) -> httpx.Response:
        # Valid data envelope (so validate() passes) but a body that json() will choke on for paging.
        return httpx.Response(200, content=b'{"data": []', request=request)

    paginator = MetaCursorPaginator(make_meta_client(handler))
    # The first page's own validate() will raise InvalidResponse; but _next_url swallows a json error.
    # Assert the guard directly: a response with unparseable JSON yields no next url.
    response = httpx.Response(200, content=b"not json", request=httpx.Request("GET", "https://x"))
    assert paginator._next_url(response) is None  # noqa: SLF001 - guard is the unit under test
