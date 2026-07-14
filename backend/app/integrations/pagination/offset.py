"""Offset/limit pagination (advance an offset until a short page is returned)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx

from app.integrations.base.client import BaseHTTPClient
from app.integrations.pagination.base import Paginator


class OffsetPaginator(Paginator):
    """Increments ``offset`` by ``page_size`` until a page returns fewer items than requested."""

    def __init__(
        self,
        *,
        extract_items: Callable[[httpx.Response], Sequence[Any]],
        page_size: int = 100,
        offset_param: str = "offset",
        limit_param: str = "limit",
        max_pages: int | None = None,
    ) -> None:
        self._extract_items = extract_items
        self._page_size = page_size
        self._offset_param = offset_param
        self._limit_param = limit_param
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
        offset = int(current.get(self._offset_param, 0))
        seen = 0
        while True:
            current[self._offset_param] = offset
            current[self._limit_param] = self._page_size
            response = client.request(method, path, params=current)
            client.metrics.record_page()
            yield response
            seen += 1
            if len(self._extract_items(response)) < self._page_size:
                return
            if self._max_pages is not None and seen >= self._max_pages:
                return
            offset += self._page_size
