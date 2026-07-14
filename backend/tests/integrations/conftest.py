"""Fixtures for Integration SDK tests.

``make_client`` builds a :class:`BaseHTTPClient` wired to an ``httpx.MockTransport`` (so no network),
with sleeping mocked out (so retries/rate-limits are instant and inspectable).
"""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest

from app.integrations import BaseHTTPClient, IntegrationConfig, RetryConfig
from app.integrations.auth.base import AuthStrategy

Handler = Callable[[httpx.Request], httpx.Response]
MakeClient = Callable[..., BaseHTTPClient]


@pytest.fixture()
def make_client() -> MakeClient:
    def _make(
        handler: Handler,
        *,
        retry: RetryConfig | None = None,
        auth: AuthStrategy | None = None,
        sleep: Callable[[float], None] | None = None,
        config: IntegrationConfig | None = None,
    ) -> BaseHTTPClient:
        cfg = config or IntegrationConfig(
            base_url="https://api.test",
            retry=retry or RetryConfig(max_retries=3, jitter=False, backoff_factor=0.01),
        )
        return BaseHTTPClient(
            cfg,
            auth=auth,
            transport=httpx.MockTransport(handler),
            sleep=sleep or (lambda _seconds: None),
        )

    return _make
