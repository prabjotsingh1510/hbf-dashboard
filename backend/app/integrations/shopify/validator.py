"""Shopify response validation.

Builds on the SDK :class:`~app.integrations.http.response.ResponseValidator` for status/JSON handling
and adds Shopify specifics: detecting a Shopify ``{"errors": …}`` body and enforcing the expected
``{"<resource>": [ … ]}`` envelope. Failures raise Shopify-typed exceptions.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.integrations.exceptions.translation import parse_retry_after
from app.integrations.http.response import ResponseValidator
from app.integrations.shopify.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
)


class ShopifyResponseValidator:
    """Validates Shopify responses and extracts the list of records under a resource key."""

    def __init__(self, *, allow_empty: bool = True) -> None:
        self._sdk = ResponseValidator(allow_empty=allow_empty)

    def validate_response(self, response: httpx.Response, *, root_key: str) -> list[Any]:
        """Validate status + body and return the list of records under ``root_key``."""
        if not response.is_success:
            self._raise_for_status(response)
        try:
            data = self._sdk.parse_json(response)
        except Exception as exc:  # ResponseValidationException (bad/empty JSON) -> Shopify-typed
            raise InvalidResponseError(
                f"Could not parse Shopify JSON: {exc}", status_code=response.status_code
            ) from exc
        return self.validate_payload(data, root_key=root_key)

    def validate_payload(self, data: Any, *, root_key: str) -> list[Any]:
        """Validate a decoded payload envelope and return the ``root_key`` list.

        Also used by the dry-run runner to validate mock JSON without any HTTP.
        """
        if isinstance(data, dict) and "errors" in data:
            raise InvalidResponseError(f"Shopify returned an error payload: {data['errors']!r}")
        if not isinstance(data, dict):
            raise InvalidResponseError(
                f"Expected a JSON object envelope, got {type(data).__name__}."
            )
        if root_key not in data:
            raise InvalidResponseError(f"Response is missing the {root_key!r} key.")
        items = data[root_key]
        if not isinstance(items, list):
            raise InvalidResponseError(
                f"{root_key!r} must be a list, got {type(items).__name__}."
            )
        return items

    def _raise_for_status(self, response: httpx.Response) -> None:
        code = response.status_code
        if code in (401, 403):
            raise AuthenticationError(f"Shopify authentication failed (HTTP {code}).", status_code=code)
        if code == 429:
            raise RateLimitError(
                f"Shopify rate limited the request (HTTP {code}).",
                retry_after=parse_retry_after(response),
                status_code=code,
            )
        raise InvalidResponseError(f"Unexpected Shopify status HTTP {code}.", status_code=code)
