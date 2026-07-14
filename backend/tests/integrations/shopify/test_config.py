"""Tests for ShopifyConfig."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from app.integrations.shopify import ShopifyConfig


def test_defaults() -> None:
    config = ShopifyConfig(_env_file=None)
    assert config.store == "example-store"
    assert config.api_version == "2024-01"
    assert config.access_token is None
    assert config.has_token is False
    assert config.dry_run is True


def test_store_normalization(config_factory: Callable[..., ShopifyConfig]) -> None:
    assert config_factory(store="my-store.myshopify.com").store == "my-store"
    assert config_factory(store="https://my-store.myshopify.com/").store == "my-store"
    assert config_factory(store="my-store").store == "my-store"


def test_base_url(config_factory: Callable[..., ShopifyConfig]) -> None:
    assert config_factory(store="acme").base_url == "https://acme.myshopify.com"


def test_invalid_api_version_rejected() -> None:
    with pytest.raises(ValidationError):
        ShopifyConfig(_env_file=None, api_version="2024")


def test_to_integration_config(config_factory: Callable[..., ShopifyConfig]) -> None:
    integration = config_factory(store="acme").to_integration_config()
    assert integration.base_url == "https://acme.myshopify.com"
    assert integration.default_headers["Accept"] == "application/json"
    assert "shopify" in integration.user_agent


def test_env_loading(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SHOPIFY_STORE", "envstore")
    monkeypatch.setenv("SHOPIFY_API_VERSION", "2025-01")
    monkeypatch.setenv("SHOPIFY_ACCESS_TOKEN", "shpat_env")
    config = ShopifyConfig(_env_file=None)
    assert config.store == "envstore"
    assert config.api_version == "2025-01"
    assert config.access_token == "shpat_env"
    assert config.has_token is True
