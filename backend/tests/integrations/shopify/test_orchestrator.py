"""Tests for the Shopify orchestrator."""

from __future__ import annotations

from collections.abc import Callable

import pytest

from app.integrations.shopify import (
    ConfigurationError,
    HealthStatus,
    ShopifyConfig,
    ShopifyOrchestrator,
)

ConfigFactory = Callable[..., ShopifyConfig]


def test_validate_configuration_ok(config_factory: ConfigFactory) -> None:
    ShopifyOrchestrator(config_factory()).validate_configuration()  # no raise


def test_validate_configuration_no_store_raises(config_factory: ConfigFactory) -> None:
    with pytest.raises(ConfigurationError):
        ShopifyOrchestrator(config_factory(store="")).validate_configuration()


def test_validate_authentication(config_factory: ConfigFactory) -> None:
    assert ShopifyOrchestrator(config_factory(access_token="shpat_x")).validate_authentication() is True
    assert ShopifyOrchestrator(config_factory(access_token=None)).validate_authentication() is False


def test_validate_endpoints(config_factory: ConfigFactory) -> None:
    paths = ShopifyOrchestrator(config_factory()).validate_endpoints()
    assert len(paths) == 5
    assert all("2024-01" in path for path in paths.values())


def test_run_dry(config_factory: ConfigFactory) -> None:
    result = ShopifyOrchestrator(config_factory(access_token="shpat_x")).run_dry()
    assert result.total_records() == 9
    assert result.health is not None
    assert result.health.status is HealthStatus.HEALTHY


def test_future_methods_raise(config_factory: ConfigFactory) -> None:
    orchestrator = ShopifyOrchestrator(config_factory())
    for method in (orchestrator.run_full, orchestrator.run_incremental, orchestrator.resume):
        with pytest.raises(NotImplementedError):
            method()
