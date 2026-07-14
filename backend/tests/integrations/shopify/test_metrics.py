"""Tests for ShopifyMetrics."""

from __future__ import annotations

from app.integrations.metrics.collector import RequestMetrics
from app.integrations.shopify import ShopifyMetrics


def test_record_and_totals() -> None:
    metrics = ShopifyMetrics()
    metrics.start()
    metrics.record_call(latency_seconds=0.1, num_bytes=100)
    metrics.record_page()
    metrics.record_retry()
    metrics.record_records(5)
    metrics.record_error()
    metrics.finish()
    assert metrics.api_calls == 1
    assert metrics.pages == 1
    assert metrics.retries == 1
    assert metrics.records_downloaded == 5
    assert metrics.bytes_downloaded == 100
    assert metrics.errors == 1
    assert metrics.duration_seconds is not None


def test_duration_none_without_timestamps() -> None:
    assert ShopifyMetrics().duration_seconds is None


def test_merge_request_metrics() -> None:
    metrics = ShopifyMetrics()
    request_metrics = RequestMetrics(
        requests=3, retries=1, pages_retrieved=2, bytes_downloaded=500, failures=1
    )
    metrics.merge_request_metrics(request_metrics)
    assert metrics.api_calls == 3
    assert metrics.retries == 1
    assert metrics.pages == 2
    assert metrics.bytes_downloaded == 500
    assert metrics.errors == 1


def test_to_dict_keys() -> None:
    keys = set(ShopifyMetrics().to_dict())
    assert {"api_calls", "pages", "retries", "records_downloaded", "bytes_downloaded", "errors"} <= keys
