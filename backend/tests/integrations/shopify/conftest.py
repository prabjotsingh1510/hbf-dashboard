"""Fixtures for Shopify tests.

``config_factory`` builds an isolated :class:`ShopifyConfig` (no ``.env`` read). ``make_shopify_client``
wires a :class:`ShopifyClient` to an ``httpx.MockTransport`` with sleeping mocked out, so retries and
rate limiting are instant and no network is touched.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.integrations.base.client import BaseHTTPClient
from app.integrations.shopify import ShopifyClient, ShopifyConfig
from app.integrations.shopify.auth import ShopifyTokenAuth

Handler = Callable[[httpx.Request], httpx.Response]


def build_config(**overrides: Any) -> ShopifyConfig:
    """Build a ShopifyConfig with test defaults, bypassing any ``.env`` file."""
    params: dict[str, Any] = {
        "store": "my-store",
        "api_version": "2024-01",
        "access_token": "shpat_test",
    }
    params.update(overrides)
    return ShopifyConfig(_env_file=None, **params)


@pytest.fixture()
def config_factory() -> Callable[..., ShopifyConfig]:
    return build_config


@pytest.fixture()
def make_shopify_client() -> Callable[..., ShopifyClient]:
    def _make(
        handler: Handler,
        *,
        config: ShopifyConfig | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> ShopifyClient:
        cfg = config or build_config()
        base = BaseHTTPClient(
            cfg.to_integration_config(),
            auth=ShopifyTokenAuth(cfg.access_token),
            transport=httpx.MockTransport(handler),
            sleep=sleep or (lambda _seconds: None),
        )
        return ShopifyClient(cfg, http_client=base)

    return _make
