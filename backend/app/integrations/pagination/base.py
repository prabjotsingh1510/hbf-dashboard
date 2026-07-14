"""Pagination base: iterate pages, and flatten pages into items.

A paginator drives a :class:`BaseHTTPClient` through successive pages until the source is exhausted.
The *shape* of pagination (cursor / offset / page-number) is the subclass; how to read the "next"
marker or the item list from a response is passed in as a small callable, so paginators stay generic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator, Sequence
from typing import Any

import httpx

from app.integrations.base.client import BaseHTTPClient


class Paginator(ABC):
    """Base class for pagination strategies."""

    @abstractmethod
    def pages(
        self,
        client: BaseHTTPClient,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
    ) -> Iterator[httpx.Response]:
        """Yield successive page responses until the source is exhausted."""

    def items(
        self,
        client: BaseHTTPClient,
        method: str,
        path: str,
        *,
        extract_items: Callable[[httpx.Response], Sequence[Any]],
        params: dict[str, Any] | None = None,
    ) -> Iterator[Any]:
        """Flatten pages into individual items using ``extract_items`` (an automatic iterator)."""
        for response in self.pages(client, method, path, params=params):
            yield from extract_items(response)
