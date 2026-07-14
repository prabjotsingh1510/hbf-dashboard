"""Shopify run metrics.

Extends the SDK's :class:`~app.integrations.metrics.collector.RequestMetrics` (api calls, retries,
bytes, pages, latency) with Shopify-run concerns: records downloaded, error count, and wall-clock
duration. Designed to later feed sync history.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from app.integrations.metrics.collector import RequestMetrics


@dataclass
class ShopifyMetrics:
    """Counters for one Shopify run (real sync or dry-run)."""

    api_calls: int = 0
    pages: int = 0
    retries: int = 0
    records_downloaded: int = 0
    bytes_downloaded: int = 0
    errors: int = 0
    total_latency_seconds: float = 0.0
    started_at: datetime | None = None
    finished_at: datetime | None = None

    def start(self) -> None:
        self.started_at = datetime.now(UTC)

    def finish(self) -> None:
        self.finished_at = datetime.now(UTC)

    def record_call(self, *, latency_seconds: float = 0.0, num_bytes: int = 0) -> None:
        self.api_calls += 1
        self.total_latency_seconds += latency_seconds
        self.bytes_downloaded += num_bytes

    def record_page(self, count: int = 1) -> None:
        self.pages += count

    def record_retry(self, count: int = 1) -> None:
        self.retries += count

    def record_records(self, count: int) -> None:
        self.records_downloaded += count

    def record_error(self, count: int = 1) -> None:
        self.errors += count

    def merge_request_metrics(self, request_metrics: RequestMetrics) -> None:
        """Fold the SDK client's HTTP metrics into this run's totals."""
        self.api_calls += request_metrics.requests
        self.retries += request_metrics.retries
        self.pages += request_metrics.pages_retrieved
        self.bytes_downloaded += request_metrics.bytes_downloaded
        self.total_latency_seconds += request_metrics.total_latency_seconds
        self.errors += request_metrics.failures

    @property
    def duration_seconds(self) -> float | None:
        """Wall-clock duration if both timestamps are set."""
        if self.started_at is None or self.finished_at is None:
            return None
        return (self.finished_at - self.started_at).total_seconds()

    def to_dict(self) -> dict[str, object]:
        return {
            "api_calls": self.api_calls,
            "pages": self.pages,
            "retries": self.retries,
            "records_downloaded": self.records_downloaded,
            "bytes_downloaded": self.bytes_downloaded,
            "errors": self.errors,
            "total_latency_seconds": round(self.total_latency_seconds, 6),
            "duration_seconds": self.duration_seconds,
        }
