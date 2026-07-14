"""Page-number pagination (increment a page number until a short page is returned)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx

from app.integrations.base.client import BaseHTTPClient
from app.integrations.pagination.base import Paginator


class PageNumberPaginator(Paginator):
    """Increments a page number until a page returns fewer items than ``page_size``."""

    def __init__(
        self,
        *,
        extract_items: Callable[[httpx.Response], Sequence[Any]],
        page_size: int = 100,
        page_param: str = "page",
        size_param: str | None = "page_size",
        start_page: int = 1,
        max_pages: int | None = None,
    ) -> None:
        self._extract_items = extract_items
        self._page_size = page_size
        self._page_param = page_param
        self._size_param = size_param
        self._start_page = start_page
        self._max_pages = max_pages

    def pages(
        self,
        client: BaseHTTPClient,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Iterator[httpx.Response]:
        current = dict(params or {})
        page = self._start_page
        seen = 0
        while True:
            current[self._page_param] = page
            if self._size_param is not None:
                current[self._size_param] = self._page_size
            response = client.request(method, path, params=current)
            client.metrics.record_page()
            yield response
            seen += 1
            if len(self._extract_items(response)) < self._page_size:
                return
            if self._max_pages is not None and seen >= self._max_pages:
                return
            page += 1
