"""Cursor-based pagination (follow a 'next cursor' until it's absent)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any

import httpx

from app.integrations.base.client import BaseHTTPClient
from app.integrations.pagination.base import Paginator


class CursorPaginator(Paginator):
    """Follows a cursor returned by each page until ``extract_next_cursor`` returns falsy."""

    def __init__(
        self,
        *,
        extract_next_cursor: Callable[[httpx.Response], str | None],
        cursor_param: str = "cursor",
        max_pages: int | None = None,
    ) -> None:
        self._extract_next_cursor = extract_next_cursor
        self._cursor_param = cursor_param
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
        seen = 0
        while True:
            response = client.request(method, path, params=current)
            client.metrics.record_page()
            yield response
            seen += 1
            if self._max_pages is not None and seen >= self._max_pages:
                return
            cursor = self._extract_next_cursor(response)
            if not cursor:
                return
            current[self._cursor_param] = cursor
