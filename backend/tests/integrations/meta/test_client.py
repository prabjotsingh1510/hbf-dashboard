"""Tests for MetaClient — GET, error translation, and record extraction via MockTransport."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from app.integrations.meta.client import MetaClient
from app.integrations.meta.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    RateLimitError,
    RetryLimitExceeded,
)
from tests.integrations.meta.conftest import data_envelope


def test_get_records_extracts_data(make_meta_client: Callable[..., MetaClient]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data_envelope([{"id": "1"}, {"id": "2"}]), request=request)

    client = make_meta_client(handler)
    records = client.get_records("/act_1234567890/campaigns")
    assert [r["id"] for r in records] == ["1", "2"]


def test_bearer_header_is_sent(make_meta_client: Callable[..., MetaClient]) -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization", "")
        return httpx.Response(200, json=data_envelope([]), request=request)

    make_meta_client(handler).get_records("/act_1234567890/ads")
    assert seen["auth"] == "Bearer meta_test_token"


@pytest.mark.parametrize("status", [401, 403])
def test_auth_statuses_translate_to_auth_error(
    make_meta_client: Callable[..., MetaClient], status: int
) -> None:
    """401/403 are not retried; they surface immediately as a Meta AuthenticationError."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "no"}}, request=request)

    with pytest.raises(AuthenticationError):
        make_meta_client(handler).get_records("/act_1234567890/campaigns")


def test_5xx_is_retried_then_surfaces(make_meta_client: Callable[..., MetaClient]) -> None:
    """500 is in the retry set, so the SDK exhausts the budget and raises a retry error."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}}, request=request)

    with pytest.raises((InvalidResponseError, RetryLimitExceeded)):
        make_meta_client(handler).get_records("/act_1234567890/campaigns")


def test_429_translates_to_rate_limit_after_retries(
    make_meta_client: Callable[..., MetaClient],
) -> None:
    """The SDK retries 429 up to the budget, then surfaces a Meta-typed RateLimitError."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "slow"}},
                              headers={"Retry-After": "0"}, request=request)

    client = make_meta_client(handler)
    with pytest.raises((RateLimitError, RetryLimitExceeded)):
        client.get_records("/act_1234567890/campaigns")


def test_context_manager_closes(make_meta_client: Callable[..., MetaClient]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data_envelope([]), request=request)

    with make_meta_client(handler) as client:
        assert client.get_records("/act_1234567890/ads") == []
    assert client.correlation_id  # still readable after close


def test_metrics_are_exposed(make_meta_client: Callable[..., MetaClient]) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=data_envelope([{"id": "1"}]), request=request)

    client = make_meta_client(handler)
    client.get_records("/act_1234567890/campaigns")
    assert client.metrics.requests == 1


def test_generic_integration_error_maps_to_invalid_response(
    make_meta_client: Callable[..., MetaClient],
) -> None:
    """A 400 (not auth, not rate-limit, not retried) surfaces as a Meta InvalidResponseError."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"error": {"message": "bad request"}}, request=request)

    with pytest.raises(InvalidResponseError):
        make_meta_client(handler).get_records("/act_1234567890/campaigns")
