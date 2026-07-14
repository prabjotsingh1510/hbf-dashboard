"""Shopify REST client.

A thin Shopify-specific wrapper over the SDK :class:`~app.integrations.base.client.BaseHTTPClient`:
it wires in Shopify auth + config and translates SDK transport errors into Shopify-typed exceptions.
GET only — Shopify ingestion is read-only, and no POST/PUT is implemented in this milestone.

Requests are real HTTP only if an ``httpx`` transport reaches the network; tests inject an
``httpx.MockTransport``, so no live Shopify call is ever made here.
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
from app.integrations.metrics.collector import RequestMetrics
from app.integrations.shopify.auth import ShopifyTokenAuth
from app.integrations.shopify.config import ShopifyConfig
from app.integrations.shopify.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
    RetryLimitExceeded,
)
from app.integrations.shopify.validator import ShopifyResponseValidator


class ShopifyClient:
    """Read-only Shopify Admin API client (GET), returning validated records."""

    def __init__(
        self,
        config: ShopifyConfig,
        *,
        transport: httpx.BaseTransport | None = None,
        http_client: BaseHTTPClient | None = None,
        validator: ShopifyResponseValidator | None = None,
    ) -> None:
        self._config = config
        self._validator = validator or ShopifyResponseValidator()
        self._client = http_client or BaseHTTPClient(
            config.to_integration_config(),
            auth=ShopifyTokenAuth(config.access_token),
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
        """GET a Shopify path, translating SDK errors into Shopify-typed exceptions."""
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

    def get_records(
        self, path: str, *, root_key: str, params: dict[str, Any] | None = None
    ) -> list[Any]:
        """GET a list endpoint and return the validated records under ``root_key``."""
        response = self.get(path, params=params)
        return self.validate(response, root_key=root_key)

    def validate(self, response: httpx.Response, *, root_key: str) -> list[Any]:
        """Validate an already-fetched response and return the records under ``root_key``."""
        return self._validator.validate_response(response, root_key=root_key)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ShopifyClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
