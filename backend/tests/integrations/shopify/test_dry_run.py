"""Tests for the Shopify dry-run runner."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from app.integrations.shopify import (
    ConfigurationError,
    DryRunner,
    InvalidResponseError,
    ShopifyConfig,
)

ConfigFactory = Callable[..., ShopifyConfig]

_EXPECTED_COUNTS = {"orders": 2, "products": 2, "customers": 2, "refunds": 1, "transactions": 2}


def test_run_counts_and_metrics(config_factory: ConfigFactory) -> None:
    result = DryRunner(config_factory()).run()
    assert result.records_by_resource == _EXPECTED_COUNTS
    assert result.total_records() == 9
    metrics = result.metrics
    assert metrics.records_downloaded == 9
    assert metrics.api_calls == 5
    assert metrics.pages == 5
    assert metrics.bytes_downloaded > 0
    assert metrics.duration_seconds is not None


def test_missing_mock_dir_raises(config_factory: ConfigFactory, tmp_path: Path) -> None:
    with pytest.raises(ConfigurationError):
        DryRunner(config_factory(), mock_dir=tmp_path).run()


def test_invalid_mock_json_raises(config_factory: ConfigFactory, tmp_path: Path) -> None:
    (tmp_path / "sample_orders.json").write_bytes(b"{not valid json")
    with pytest.raises(InvalidResponseError):
        DryRunner(config_factory(), mock_dir=tmp_path).run()


def test_result_to_dict(config_factory: ConfigFactory) -> None:
    data = DryRunner(config_factory()).run().to_dict()
    assert data["total_records"] == 9
    assert "metrics" in data
    assert data["health"] is None  # set by the orchestrator, not the runner
