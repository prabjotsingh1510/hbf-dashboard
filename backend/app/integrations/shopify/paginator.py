"""Shopify cursor pagination.

Shopify REST paginates via a ``Link`` header: ``<https://…?page_info=…>; rel="next"``. This paginator
follows the ``rel="next"`` URL until it is absent. It also offers a dry-run simulation that chunks
in-memory records into pages without any HTTP.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from typing import Any

import httpx

from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.exceptions import PaginationError

_NEXT_LINK_RE = re.compile(r'<(?P<url>[^>]+)>;\s*rel="next"')


def parse_next_link(link_header: str | None) -> str | None:
    """Extract the ``rel="next"`` URL from a Shopify ``Link`` header, or ``None`` if absent."""
    if not link_header:
        return None
    match = _NEXT_LINK_RE.search(link_header)
    return match.group("url") if match else None


class ShopifyCursorPaginator:
    """Follows Shopify ``Link: … rel="next"`` headers to iterate all pages of a list endpoint."""

    def __init__(self, client: ShopifyClient, *, max_pages: int | None = None) -> None:
        self._client = client
        self._max_pages = max_pages

    def pages(
        self, path: str, *, params: dict[str, Any] | None = None
    ) -> Iterator[httpx.Response]:
        """Yield each page response, following the Shopify ``Link`` next url."""
        response = self._client.get(path, params=params)
        yield response
        pages_seen = 1
        next_url = parse_next_link(response.headers.get("Link"))
        while next_url:
            if self._max_pages is not None and pages_seen >= self._max_pages:
                return
            # Shopify's next url is absolute and already carries page_info + limit.
            response = self._client.get(next_url)
            yield response
            pages_seen += 1
            new_next = parse_next_link(response.headers.get("Link"))
            if new_next == next_url:
                raise PaginationError("Shopify pagination did not advance (repeated next link).")
            next_url = new_next

    def records(
        self, path: str, *, root_key: str, params: dict[str, Any] | None = None
    ) -> Iterator[Any]:
        """Yield individual records across all pages (an automatic iterator)."""
        for response in self.pages(path, params=params):
            yield from self._client.validate(response, root_key=root_key)

    @staticmethod
    def simulate_pages(records: Sequence[Any], *, page_size: int) -> Iterator[list[Any]]:
        """Dry-run simulation: split in-memory records into pages of ``page_size`` (no HTTP)."""
        if page_size < 1:
            raise PaginationError("page_size must be >= 1")
        for start in range(0, len(records), page_size):
            yield list(records[start : start + page_size])
