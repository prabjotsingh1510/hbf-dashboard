"""Meta Graph API cursor pagination.

Meta paginates with a ``paging.next`` field holding an absolute URL that already carries the cursor
(``after``) and every original query parameter. This paginator follows that URL until it is absent —
the same contract as ``ShopifyCursorPaginator``, differing only in *where* the next link lives (a JSON
body field, not a ``Link`` header). It guards against a non-advancing cursor and offers a dry-run
simulation that chunks in-memory records with no HTTP.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import Any

import httpx

from app.integrations.meta.client import MetaClient
from app.integrations.meta.exceptions import PaginationError
from app.integrations.meta.validator import MetaResponseValidator


class MetaCursorPaginator:
    """Follows Meta ``paging.next`` URLs to iterate all pages of an edge."""

    def __init__(
        self,
        client: MetaClient,
        *,
        max_pages: int | None = None,
        validator: MetaResponseValidator | None = None,
    ) -> None:
        self._client = client
        self._max_pages = max_pages
        self._validator = validator or MetaResponseValidator()

    def pages(self, path: str, *, params: dict[str, Any] | None = None) -> Iterator[httpx.Response]:
        """Yield each page response, following the Meta ``paging.next`` url."""
        response = self._client.get(path, params=params)
        yield response
        pages_seen = 1
        next_url = self._next_url(response)
        while next_url:
            if self._max_pages is not None and pages_seen >= self._max_pages:
                return
            # Meta's next url is absolute and already carries after + the original fields/params.
            new_response = self._client.get(next_url)
            yield new_response
            pages_seen += 1
            candidate = self._next_url(new_response)
            if candidate == next_url:
                raise PaginationError("Meta pagination did not advance (repeated next link).")
            next_url = candidate

    def records(self, path: str, *, params: dict[str, Any] | None = None) -> Iterator[Any]:
        """Yield individual records across all pages (an automatic iterator)."""
        for response in self.pages(path, params=params):
            yield from self._client.validate(response)

    def _next_url(self, response: httpx.Response) -> str | None:
        try:
            return self._validator.next_cursor(response.json())
        except ValueError:
            return None

    @staticmethod
    def simulate_pages(records: Sequence[Any], *, page_size: int) -> Iterator[list[Any]]:
        """Dry-run simulation: split in-memory records into pages of ``page_size`` (no HTTP)."""
        if page_size < 1:
            raise PaginationError("page_size must be >= 1")
        for start in range(0, len(records), page_size):
            yield list(records[start : start + page_size])
