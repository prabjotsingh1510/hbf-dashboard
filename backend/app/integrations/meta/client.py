"""Meta Graph API client.

A thin Meta-specific wrapper over the SDK :class:`~app.integrations.base.client.BaseHTTPClient`: it
wires in Meta auth + config and translates SDK transport errors into Meta-typed exceptions. GET only
— Meta ingestion is read-only, and no POST/PUT is implemented in this milestone.

Requests are real HTTP only if an ``httpx`` transport reaches the network; tests inject an
``httpx.MockTransport``, so no live Meta call is ever made here. This mirrors ``shopify/client.py``;
the only structural difference is the envelope (``data`` instead of a per-resource key), which the
validator owns.
"""

from __future__ import annotations

from types import TracebackType
from typing import Any

import httpx

from app.integrations.base.client import BaseHTTPClient
from app.integrations.exceptions.errors import (
    AuthenticationException,
    IntegrationError,
    RateLimitException,
    RetryException,
)
from app.integrations.meta.auth import build_auth_strategy
from app.integrations.meta.config import MetaConfig
from app.integrations.meta.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
    RetryLimitExceeded,
)
from app.integrations.meta.validator import MetaResponseValidator
from app.integrations.metrics.collector import RequestMetrics


class MetaClient:
    """Read-only Meta Graph API client (GET), returning validated records under ``data``."""

    def __init__(
        self,
        config: MetaConfig,
        *,
        transport: httpx.BaseTransport | None = None,
        http_client: BaseHTTPClient | None = None,
        validator: MetaResponseValidator | None = None,
    ) -> None:
        self._config = config
        self._validator = validator or MetaResponseValidator()
        self._client = http_client or BaseHTTPClient(
            config.to_integration_config(),
            auth=build_auth_strategy(config.access_token),
            transport=transport,
        )

    @property
    def metrics(self) -> RequestMetrics:
        """The underlying HTTP metrics (requests, retries, bytes, pages, latency)."""
        return self._client.metrics

    @property
    def correlation_id(self) -> str:
        return self._client.correlation_id

    def get(self, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
        """GET a Meta path, translating SDK errors into Meta-typed exceptions."""
        try:
            return self._client.get(path, params=params)
        except AuthenticationException as exc:
            raise AuthenticationError(
                str(exc), status_code=exc.status_code, request_id=exc.request_id
            ) from exc
        except RateLimitException as exc:
            raise RateLimitError(
                str(exc), retry_after=exc.retry_after, status_code=exc.status_code
            ) from exc
        except RetryException as exc:
            raise RetryLimitExceeded(str(exc), attempts=exc.attempts) from exc
        except IntegrationError as exc:
            raise InvalidResponseError(str(exc), status_code=exc.status_code) from exc

    def get_records(self, path: str, *, params: dict[str, Any] | None = None) -> list[Any]:
        """GET an edge and return the validated records under ``data``."""
        response = self.get(path, params=params)
        return self.validate(response)

    def validate(self, response: httpx.Response) -> list[Any]:
        """Validate an already-fetched response and return the records under ``data``."""
        return self._validator.validate_response(response)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> MetaClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
