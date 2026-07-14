"""Response validation and JSON parsing.

Separates "is this response acceptable?" (status) from "give me its body" (JSON), and turns both
kinds of problem into typed SDK errors. The HTTP client validates status after retries are exhausted;
callers use :meth:`parse_json` to read bodies safely.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.integrations.exceptions.errors import ResponseValidationException
from app.integrations.exceptions.translation import translate_http_error


class ResponseValidator:
    """Validates HTTP responses and parses JSON bodies."""

    def __init__(self, *, allow_empty: bool = True) -> None:
        self._allow_empty = allow_empty

    def validate_status(self, response: httpx.Response, *, request_id: str | None = None) -> None:
        """Raise a translated :class:`IntegrationError` for a non-2xx response."""
        if response.is_success:
            return
        raise translate_http_error(response, request_id=request_id)

    def parse_json(self, response: httpx.Response, *, request_id: str | None = None) -> Any:
        """Parse the body as JSON.

        An empty body returns ``None`` (when ``allow_empty``); malformed JSON raises
        :class:`ResponseValidationException`.
        """
        if not response.content:
            if self._allow_empty:
                return None
            raise ResponseValidationException(
                "Unexpected empty response body.",
                status_code=response.status_code,
                request_id=request_id,
            )
        try:
            return response.json()
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ResponseValidationException(
                f"Response body is not valid JSON: {exc}",
                status_code=response.status_code,
                request_id=request_id,
            ) from exc
