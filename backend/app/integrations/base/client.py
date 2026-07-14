"""The reusable base HTTP client every platform integration uses.

Composes authentication, retry, rate limiting, response validation, and metrics around a synchronous
``httpx.Client``. Every collaborator is injectable (constructor DI) — in particular an
``httpx.MockTransport`` can be supplied so the client is fully testable with no network.

Responsibilities: build/merge headers, assign request + correlation ids, rate-limit, send with retry
and backoff, honor ``Retry-After``, translate failures into SDK exceptions, record metrics, and log
each attempt in a structured way. It contains **no** platform-specific logic.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from types import TracebackType
from typing import Any

import httpx
from loguru import logger

from app.integrations.auth.base import AuthStrategy, NoAuth
from app.integrations.config import IntegrationConfig
from app.integrations.exceptions.errors import (
    IntegrationError,
    RateLimitException,
    RetryException,
    TimeoutException,
)
from app.integrations.exceptions.translation import parse_retry_after, translate_http_error
from app.integrations.http.response import ResponseValidator
from app.integrations.metrics.collector import RequestMetrics
from app.integrations.ratelimit.limiter import RateLimiter
from app.integrations.retry.policy import RetryPolicy
from app.integrations.utils.ids import (
    CORRELATION_ID_HEADER,
    REQUEST_ID_HEADER,
    new_correlation_id,
    new_request_id,
)


class BaseHTTPClient:
    """Robust, reusable synchronous HTTP client for external platform APIs."""

    def __init__(
        self,
        config: IntegrationConfig,
        *,
        auth: AuthStrategy | None = None,
        transport: httpx.BaseTransport | None = None,
        client: httpx.Client | None = None,
        retry_policy: RetryPolicy | None = None,
        rate_limiter: RateLimiter | None = None,
        validator: ResponseValidator | None = None,
        metrics: RequestMetrics | None = None,
        correlation_id: str | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._auth = auth or NoAuth()
        self._retry = retry_policy or RetryPolicy(config.retry)
        self._rate_limiter = rate_limiter or RateLimiter(config.rate_limit, clock=clock, sleep=sleep)
        self._validator = validator or ResponseValidator()
        self._metrics = metrics or RequestMetrics()
        self._clock = clock
        self._sleep = sleep
        self._correlation_id = correlation_id or new_correlation_id()
        self._owns_client = client is None
        self._client = client or self._build_client(transport)

    # ------------------------------------------------------------------ lifecycle
    def _build_client(self, transport: httpx.BaseTransport | None) -> httpx.Client:
        headers = {"User-Agent": self._config.user_agent, **self._config.default_headers}
        return httpx.Client(
            base_url=self._config.base_url,
            timeout=self._config.timeout.to_httpx(),
            headers=headers,
            verify=self._config.verify_ssl,
            transport=transport,
        )

    def close(self) -> None:
        """Close the underlying httpx client (only if this instance created it)."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> BaseHTTPClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()

    # ------------------------------------------------------------------ properties
    @property
    def metrics(self) -> RequestMetrics:
        """Accumulated request metrics (later folded into sync history)."""
        return self._metrics

    @property
    def correlation_id(self) -> str:
        """Correlation id shared by every request from this client."""
        return self._correlation_id

    # ------------------------------------------------------------------ verbs
    def get(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", path, **kwargs)

    def patch(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PATCH", path, **kwargs)

    def delete(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("DELETE", path, **kwargs)

    # ------------------------------------------------------------------ core
    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        """Send a request with rate limiting, retries/backoff, validation, and metrics."""
        request_headers = self._prepare_headers(headers)
        request_id = request_headers[REQUEST_ID_HEADER]
        bound = logger.bind(request_id=request_id, correlation_id=self._correlation_id)

        attempt = 0
        while True:
            attempt += 1
            self._rate_limiter.acquire()
            started = self._clock()
            try:
                response = self._client.request(
                    method, path, params=params, json=json, headers=request_headers
                )
            except httpx.HTTPError as exc:
                self._metrics.record_failure()
                if self._retry.is_retryable_exception(exc) and self._retry.has_attempts_left(attempt):
                    self._metrics.record_retry()
                    delay = self._retry.compute_delay(attempt)
                    bound.warning(
                        "{} {} failed ({}); retry {} in {:.3f}s", method, path,
                        type(exc).__name__, attempt, delay,
                    )
                    self._sleep(delay)
                    continue
                raise self._translate_exception(
                    exc, method=method, path=path, request_id=request_id, attempt=attempt
                ) from exc

            latency = self._clock() - started
            self._metrics.record_request(latency_seconds=latency, num_bytes=len(response.content))
            bound.debug(
                "{} {} -> {} in {:.3f}s (attempt {})",
                method, path, response.status_code, latency, attempt,
            )

            if response.is_success:
                return response

            if self._retry.is_retryable_status(response.status_code) and self._retry.has_attempts_left(
                attempt
            ):
                self._metrics.record_retry()
                retry_after = parse_retry_after(response)
                delay = self._retry.compute_delay(attempt, retry_after=retry_after)
                bound.warning(
                    "{} {} -> {}; retry {} in {:.3f}s", method, path,
                    response.status_code, attempt, delay,
                )
                if retry_after is not None:
                    self._rate_limiter.wait_for_retry_after(delay)
                else:
                    self._sleep(delay)
                continue

            raise self._error_for_response(response, request_id=request_id, attempt=attempt)

    # ------------------------------------------------------------------ helpers
    def _prepare_headers(self, extra: Mapping[str, str] | None) -> dict[str, str]:
        headers: dict[str, str] = {}
        self._auth.apply(headers)
        if extra:
            headers.update({key: str(value) for key, value in extra.items()})
        headers.setdefault(REQUEST_ID_HEADER, new_request_id())
        headers.setdefault(CORRELATION_ID_HEADER, self._correlation_id)
        return headers

    def _translate_exception(
        self, exc: httpx.HTTPError, *, method: str, path: str, request_id: str, attempt: int
    ) -> IntegrationError:
        if isinstance(exc, httpx.TimeoutException):
            return TimeoutException(
                f"Request timed out after {attempt} attempt(s).",
                request_id=request_id, method=method, url=path,
            )
        if self._retry.is_retryable_exception(exc):
            return RetryException(
                f"Retries exhausted after {attempt} attempt(s): {exc}",
                attempts=attempt, request_id=request_id, method=method, url=path,
            )
        return IntegrationError(
            f"HTTP request failed: {exc}", request_id=request_id, method=method, url=path
        )

    def _error_for_response(
        self, response: httpx.Response, *, request_id: str, attempt: int
    ) -> IntegrationError:
        code = response.status_code
        url = str(response.request.url) if response.request is not None else None
        method = response.request.method if response.request is not None else None
        if self._retry.is_retryable_status(code):
            # Retryable status but the retry budget is spent.
            if code == 429:
                return RateLimitException(
                    "Rate limited; retries exhausted.",
                    retry_after=parse_retry_after(response),
                    status_code=code, request_id=request_id, method=method, url=url,
                )
            return RetryException(
                f"Retries exhausted after {attempt} attempt(s) (status {code}).",
                attempts=attempt, status_code=code, request_id=request_id, method=method, url=url,
            )
        return translate_http_error(response, request_id=request_id)

    def parse_json(self, response: httpx.Response) -> Any:
        """Parse a response body as JSON via the configured validator."""
        return self._validator.parse_json(response)
