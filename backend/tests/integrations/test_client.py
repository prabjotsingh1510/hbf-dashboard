"""End-to-end tests for BaseHTTPClient via httpx.MockTransport (no real network)."""

from __future__ import annotations

import httpx
import pytest

from app.integrations import (
    AuthenticationException,
    BearerTokenAuth,
    IntegrationError,
    RateLimitException,
    RetryConfig,
    RetryException,
    TimeoutException,
)
from tests.integrations.conftest import MakeClient


def test_verbs_dispatch_correct_method(make_client: MakeClient) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.method)
        return httpx.Response(200, json={})

    client = make_client(handler)
    client.get("/a")
    client.post("/a")
    client.put("/a")
    client.patch("/a")
    client.delete("/a")
    assert seen == ["GET", "POST", "PUT", "PATCH", "DELETE"]


def test_success_records_metrics(make_client: MakeClient) -> None:
    client = make_client(lambda request: httpx.Response(200, json={"ok": True}))
    response = client.get("/a")
    assert response.json() == {"ok": True}
    assert client.metrics.requests == 1
    assert client.metrics.bytes_downloaded > 0


def test_request_and_correlation_headers(make_client: MakeClient) -> None:
    captured: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request.headers)
        return httpx.Response(200, json={})

    client = make_client(handler)
    client.get("/a")
    client.get("/b")
    assert captured[0]["X-Request-ID"] != captured[1]["X-Request-ID"]  # unique per request
    assert captured[0]["X-Correlation-ID"] == captured[1]["X-Correlation-ID"]  # shared per client
    assert captured[0]["X-Correlation-ID"] == client.correlation_id


def test_retry_on_503_then_success(make_client: MakeClient) -> None:
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(503) if attempts["n"] < 3 else httpx.Response(200, json={"ok": 1})

    slept: list[float] = []
    client = make_client(handler, sleep=slept.append)
    response = client.get("/a")
    assert response.status_code == 200
    assert attempts["n"] == 3
    assert len(slept) == 2  # two retries
    assert client.metrics.retries == 2


def test_retry_exhausted_raises_retry_exception(make_client: MakeClient) -> None:
    client = make_client(
        lambda request: httpx.Response(503),
        retry=RetryConfig(max_retries=2, jitter=False, backoff_factor=0.01),
    )
    with pytest.raises(RetryException) as exc_info:
        client.get("/a")
    assert exc_info.value.attempts == 3  # 1 + 2 retries


def test_429_retry_after_is_honored(make_client: MakeClient) -> None:
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "4"})
        return httpx.Response(200, json={})

    slept: list[float] = []
    client = make_client(handler, sleep=slept.append)
    client.get("/a")
    assert 4.0 in slept  # honored the server's Retry-After


def test_429_exhausted_raises_rate_limit_exception(make_client: MakeClient) -> None:
    client = make_client(
        lambda request: httpx.Response(429),
        retry=RetryConfig(max_retries=1, jitter=False, backoff_factor=0.01),
    )
    with pytest.raises(RateLimitException):
        client.get("/a")


def test_401_raises_authentication_exception(make_client: MakeClient) -> None:
    client = make_client(lambda request: httpx.Response(401), auth=BearerTokenAuth("bad"))
    with pytest.raises(AuthenticationException) as exc_info:
        client.get("/a")
    assert exc_info.value.status_code == 401


def test_404_is_not_retried(make_client: MakeClient) -> None:
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(404)

    client = make_client(handler)
    with pytest.raises(IntegrationError) as exc_info:
        client.get("/a")
    assert type(exc_info.value) is IntegrationError  # not a subclass
    assert exc_info.value.status_code == 404
    assert attempts["n"] == 1  # 404 is not retryable


def test_timeout_raises_timeout_exception(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    client = make_client(handler, retry=RetryConfig(max_retries=0))
    with pytest.raises(TimeoutException):
        client.get("/a")
    assert client.metrics.failures == 1


def test_transport_error_retried_then_retry_exception(make_client: MakeClient) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    slept: list[float] = []
    client = make_client(
        handler, retry=RetryConfig(max_retries=1, jitter=False, backoff_factor=0.01), sleep=slept.append
    )
    with pytest.raises(RetryException):
        client.get("/a")
    assert len(slept) == 1  # one retry before giving up
    assert client.metrics.failures == 2


def test_parse_json_via_client(make_client: MakeClient) -> None:
    client = make_client(lambda request: httpx.Response(200, json={"a": 1}))
    assert client.parse_json(client.get("/a")) == {"a": 1}


def test_context_manager_closes(make_client: MakeClient) -> None:
    with make_client(lambda request: httpx.Response(200, json={})) as client:
        assert client.get("/a").status_code == 200
