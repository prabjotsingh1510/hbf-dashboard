"""Tests for request metrics and the id/redaction utilities."""

from __future__ import annotations

from app.integrations import RequestMetrics
from app.integrations.utils import new_correlation_id, new_request_id, redact_headers


def test_metrics_record_and_average() -> None:
    metrics = RequestMetrics()
    metrics.record_request(latency_seconds=0.2, num_bytes=100)
    metrics.record_request(latency_seconds=0.4, num_bytes=50)
    metrics.record_failure()
    metrics.record_retry()
    metrics.record_page(2)
    assert metrics.requests == 2
    assert metrics.failures == 1
    assert metrics.retries == 1
    assert metrics.pages_retrieved == 2
    assert metrics.bytes_downloaded == 150
    assert abs(metrics.average_latency_seconds - 0.3) < 1e-9


def test_metrics_merge() -> None:
    a = RequestMetrics(requests=1, retries=1)
    b = RequestMetrics(requests=2, failures=1, pages_retrieved=3)
    a.merge(b)
    assert a.requests == 3
    assert a.failures == 1
    assert a.pages_retrieved == 3


def test_metrics_to_dict_keys() -> None:
    keys = set(RequestMetrics().to_dict())
    assert {"requests", "failures", "retries", "average_latency_seconds", "pages_retrieved"} <= keys


def test_ids_are_unique() -> None:
    assert new_request_id() != new_request_id()
    assert new_correlation_id() != new_correlation_id()


def test_redact_headers_masks_sensitive() -> None:
    redacted = redact_headers(
        {"Authorization": "Bearer secret", "X-API-Key": "k", "Accept": "application/json"}
    )
    assert redacted["Authorization"] == "***REDACTED***"
    assert redacted["X-API-Key"] == "***REDACTED***"
    assert redacted["Accept"] == "application/json"
