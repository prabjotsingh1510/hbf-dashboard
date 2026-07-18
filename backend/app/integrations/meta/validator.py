"""Meta Graph API response validation.

Builds on the SDK :class:`~app.integrations.http.response.ResponseValidator` for status/JSON handling
and adds Meta specifics. This is where the framework-agnosticism actually gets tested: Meta's envelope
is nothing like Shopify's.

* Shopify: ``{"<resource>": [ ... ]}`` — the list is under a per-resource key.
* Meta:    ``{"data": [ ... ], "paging": { "cursors": {...}, "next": "<url>" }}`` — always ``data``,
  with pagination in a sibling ``paging`` object.

Errors also differ: Meta returns ``{"error": {"message", "type", "code"}}``, and some rate-limit
conditions arrive as an error *code* (4, 17, 32, 613) rather than an HTTP 429. Both are mapped to the
same Meta-typed exceptions the client already translates, so the SDK retry/backoff path is shared.
"""

from __future__ import annotations

from typing import Any

import httpx

from app.integrations.exceptions.translation import parse_retry_after
from app.integrations.http.response import ResponseValidator
from app.integrations.meta.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
)

#: The envelope key Meta always returns list results under.
DATA_KEY = "data"
#: The sibling object carrying cursors and the next-page URL.
PAGING_KEY = "paging"
#: Meta error codes that mean "you are being throttled" even under a non-429 status.
_RATE_LIMIT_ERROR_CODES: frozenset[int] = frozenset({4, 17, 32, 613})


class MetaResponseValidator:
    """Validates Meta responses and extracts the ``data`` list."""

    def __init__(self, *, allow_empty: bool = True) -> None:
        self._sdk = ResponseValidator(allow_empty=allow_empty)

    def validate_response(self, response: httpx.Response) -> list[Any]:
        """Validate status + body and return the records under ``data``."""
        if not response.is_success:
            self._raise_for_status(response)
        try:
            data = self._sdk.parse_json(response)
        except Exception as exc:  # ResponseValidationException (bad/empty JSON) -> Meta-typed
            raise InvalidResponseError(
                f"Could not parse Meta JSON: {exc}", status_code=response.status_code
            ) from exc
        return self.validate_payload(data)

    def validate_payload(self, data: Any) -> list[Any]:
        """Validate a decoded envelope and return the ``data`` list.

        Also used by the dry-run runner to validate mock JSON without any HTTP.
        """
        if not isinstance(data, dict):
            raise InvalidResponseError(
                f"Expected a JSON object envelope, got {type(data).__name__}."
            )
        if "error" in data:
            self._raise_for_error_body(data["error"])
        if DATA_KEY not in data:
            raise InvalidResponseError(f"Response is missing the {DATA_KEY!r} key.")
        items = data[DATA_KEY]
        if not isinstance(items, list):
            raise InvalidResponseError(f"{DATA_KEY!r} must be a list, got {type(items).__name__}.")
        return items

    @staticmethod
    def next_cursor(data: Any) -> str | None:
        """Return the ``paging.next`` URL if present, else ``None`` (the last page).

        Kept beside the validator because it reads the same envelope; the client uses it to follow
        pages, and the dry run asserts its shape without any HTTP.
        """
        if not isinstance(data, dict):
            return None
        paging = data.get(PAGING_KEY)
        if not isinstance(paging, dict):
            return None
        nxt = paging.get("next")
        return nxt if isinstance(nxt, str) and nxt else None

    def _raise_for_error_body(self, error: Any) -> None:
        message = error.get("message") if isinstance(error, dict) else str(error)
        code = error.get("code") if isinstance(error, dict) else None
        if isinstance(code, int) and code in _RATE_LIMIT_ERROR_CODES:
            raise RateLimitError(f"Meta usage limit reached (error code {code}): {message}")
        raise InvalidResponseError(f"Meta returned an error payload: {message!r}")

    def _raise_for_status(self, response: httpx.Response) -> None:
        code = response.status_code
        if code in (401, 403):
            raise AuthenticationError(f"Meta authentication failed (HTTP {code}).", status_code=code)
        if code == 429:
            raise RateLimitError(
                f"Meta rate limited the request (HTTP {code}).",
                retry_after=parse_retry_after(response),
                app_usage_pct=_parse_app_usage(response),
                status_code=code,
            )
        raise InvalidResponseError(f"Unexpected Meta status HTTP {code}.", status_code=code)


def _parse_app_usage(response: httpx.Response) -> float | None:
    """Best-effort read of the highest percentage in Meta's ``X-App-Usage`` header.

    The header is a JSON object of percentages (call_count / total_time / total_cputime). We surface
    the worst one for diagnostics; a parse failure is non-fatal — it is a hint, not a control signal.
    """
    header = response.headers.get("x-app-usage")
    if not header:
        return None
    try:
        import json

        usage = json.loads(header)
        values = [float(v) for v in usage.values() if isinstance(v, (int, float))]
        return max(values) if values else None
    except (ValueError, TypeError):
        return None
