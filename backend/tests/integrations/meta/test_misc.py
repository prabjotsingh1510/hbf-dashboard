"""Tests for the smaller Meta modules: retry, metrics, health, exceptions."""

from __future__ import annotations

import pytest

from app.integrations.exceptions.errors import IntegrationError
from app.integrations.meta.exceptions import (
    ConfigurationError,
    MetaError,
    RateLimitError,
    RetryLimitExceeded,
)
from app.integrations.meta.health import HealthStatus, check_health
from app.integrations.meta.metrics import MetaMetrics
from app.integrations.meta.retry import (
    META_RETRY_STATUS_CODES,
    build_meta_retry_config,
    build_meta_retry_policy,
)
from app.integrations.metrics.collector import RequestMetrics
from tests.integrations.meta.conftest import build_config


# --------------------------------------------------------------------------- retry
def test_retry_config_defaults() -> None:
    config = build_meta_retry_config()
    assert config.max_retries == 5
    assert config.respect_retry_after is True
    assert config.retry_status_codes == META_RETRY_STATUS_CODES
    assert 429 in config.retry_status_codes and 503 in config.retry_status_codes


def test_retry_policy_builds_from_config() -> None:
    assert build_meta_retry_policy() is not None
    assert build_meta_retry_policy(build_meta_retry_config(max_retries=2)) is not None


# --------------------------------------------------------------------------- metrics
def test_metrics_record_and_summarise() -> None:
    metrics = MetaMetrics()
    metrics.start()
    metrics.record_call(latency_seconds=0.1, num_bytes=100)
    metrics.record_page()
    metrics.record_records(3)
    metrics.record_error()
    metrics.finish()

    payload = metrics.to_dict()
    assert payload["api_calls"] == 1
    assert payload["pages"] == 1
    assert payload["records_downloaded"] == 3
    assert payload["errors"] == 1
    assert payload["duration_seconds"] is not None


def test_metrics_merge_request_metrics() -> None:
    metrics = MetaMetrics()
    sdk = RequestMetrics(requests=4, retries=1, pages_retrieved=2, bytes_downloaded=500, failures=1)
    metrics.merge_request_metrics(sdk)
    assert metrics.api_calls == 4
    assert metrics.retries == 1
    assert metrics.pages == 2
    assert metrics.errors == 1


def test_duration_is_none_before_finish() -> None:
    assert MetaMetrics().duration_seconds is None


# --------------------------------------------------------------------------- health
def test_health_healthy_needs_account_token_and_dry_run_enabled() -> None:
    """HEALTHY is the fully-ready state: account + token + dry-run still on (nothing to warn about)."""
    health = check_health(build_config(account_id="123", access_token="t", dry_run=True))
    assert health.status is HealthStatus.HEALTHY
    assert health.configuration_valid is True
    assert health.authentication_configured is True


def test_health_degraded_without_token() -> None:
    health = check_health(build_config(account_id="123", access_token=None))
    assert health.status is HealthStatus.DEGRADED
    assert any("access token" in w for w in health.warnings)


def test_health_unhealthy_without_account() -> None:
    health = check_health(build_config(account_id="0", access_token="t"))
    assert health.status is HealthStatus.UNHEALTHY
    assert any("ad-account" in e for e in health.errors)


def test_health_degraded_when_dry_run_disabled() -> None:
    """Disabling dry-run means live requests would fire — a warning, hence degraded."""
    health = check_health(build_config(account_id="123", access_token="t", dry_run=False))
    assert health.status is HealthStatus.DEGRADED
    assert health.dry_run_enabled is False
    assert any("Dry-run is disabled" in w for w in health.warnings)


def test_health_to_dict_is_serialisable() -> None:
    payload = check_health(build_config()).to_dict()
    assert set(payload) >= {"status", "configuration_valid", "authentication_configured"}


# --------------------------------------------------------------------------- exceptions
def test_exception_hierarchy_roots_at_the_sdk() -> None:
    """Meta errors must be catchable as IntegrationError, like every other connector."""
    assert issubclass(MetaError, IntegrationError)
    assert issubclass(ConfigurationError, MetaError)


def test_rate_limit_carries_retry_after_and_usage() -> None:
    err = RateLimitError("slow", retry_after=5.0, app_usage_pct=90.0)
    assert err.retry_after == 5.0
    assert err.app_usage_pct == 90.0


def test_retry_limit_exceeded_carries_attempts() -> None:
    assert RetryLimitExceeded("gave up", attempts=6).attempts == 6


def test_meta_errors_are_raisable() -> None:
    with pytest.raises(IntegrationError):
        raise ConfigurationError("bad")
