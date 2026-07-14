"""Tests for Shopify connector health."""

from __future__ import annotations

from collections.abc import Callable

from app.integrations.shopify import HealthStatus, ShopifyConfig, check_health


def test_healthy_with_token_and_dry_run(config_factory: Callable[..., ShopifyConfig]) -> None:
    health = check_health(config_factory(access_token="shpat_abc", dry_run=True))
    assert health.status is HealthStatus.HEALTHY
    assert health.authentication_configured is True
    assert health.warnings == []


def test_degraded_without_token(config_factory: Callable[..., ShopifyConfig]) -> None:
    health = check_health(config_factory(access_token=None))
    assert health.status is HealthStatus.DEGRADED
    assert health.authentication_configured is False
    assert any("token" in w for w in health.warnings)


def test_degraded_when_dry_run_disabled(config_factory: Callable[..., ShopifyConfig]) -> None:
    health = check_health(config_factory(access_token="shpat_abc", dry_run=False))
    assert health.status is HealthStatus.DEGRADED
    assert any("Dry-run" in w for w in health.warnings)


def test_unhealthy_without_store(config_factory: Callable[..., ShopifyConfig]) -> None:
    health = check_health(config_factory(store=""))
    assert health.status is HealthStatus.UNHEALTHY
    assert health.configuration_valid is False
    assert health.errors


def test_to_dict(config_factory: Callable[..., ShopifyConfig]) -> None:
    data = check_health(config_factory()).to_dict()
    assert data["status"] in {"healthy", "degraded", "unhealthy"}
    assert "authentication_configured" in data
    assert "dry_run_enabled" in data
