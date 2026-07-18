"""Fixtures for Meta integration tests.

``build_config`` builds an isolated :class:`MetaConfig` (no ``.env`` read). ``make_meta_client`` wires
a :class:`MetaClient` to an ``httpx.MockTransport`` with sleeping mocked out, so retries and rate
limiting are instant and no network is ever touched. Mirrors the Shopify test conftest.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.integrations.base.client import BaseHTTPClient
from app.integrations.meta.auth import build_auth_strategy
from app.integrations.meta.client import MetaClient
from app.integrations.meta.config import MetaConfig

Handler = Callable[[httpx.Request], httpx.Response]

ACCOUNT_ID = "1234567890"
API_VERSION = "v19.0"


def build_config(**overrides: Any) -> MetaConfig:
    """Build a MetaConfig with test defaults, bypassing any ``.env`` file."""
    params: dict[str, Any] = {
        "account_id": ACCOUNT_ID,
        "api_version": API_VERSION,
        "access_token": "meta_test_token",
    }
    params.update(overrides)
    return MetaConfig(_env_file=None, **params)


@pytest.fixture()
def config_factory() -> Callable[..., MetaConfig]:
    return build_config


@pytest.fixture()
def make_meta_client() -> Callable[..., MetaClient]:
    def _make(
        handler: Handler,
        *,
        config: MetaConfig | None = None,
        sleep: Callable[[float], None] | None = None,
    ) -> MetaClient:
        cfg = config or build_config()
        base = BaseHTTPClient(
            cfg.to_integration_config(),
            auth=build_auth_strategy(cfg.access_token),
            transport=httpx.MockTransport(handler),
            sleep=sleep or (lambda _seconds: None),
        )
        return MetaClient(cfg, http_client=base)

    return _make


def data_envelope(records: list[dict[str, Any]], *, next_url: str | None = None) -> dict[str, Any]:
    """Build Meta's ``{"data": [...], "paging": {...}}`` envelope."""
    paging: dict[str, Any] = {"cursors": {"before": "B", "after": "A"}}
    if next_url is not None:
        paging["next"] = next_url
    return {"data": records, "paging": paging}
