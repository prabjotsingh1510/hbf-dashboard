"""Request metrics collected by the HTTP client.

A :class:`RequestMetrics` accumulates counters over a client's lifetime (or one connector run). These
are designed to later feed sync history: a connector reads ``client.metrics`` and folds the totals
into ``SyncStatistics`` / ``system.api_sync_logs``.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RequestMetrics:
    """Mutable counters for HTTP activity."""

    requests: int = 0
    failures: int = 0
    retries: int = 0
    total_latency_seconds: float = 0.0
    bytes_downloaded: int = 0
    pages_retrieved: int = 0

    def record_request(self, *, latency_seconds: float, num_bytes: int) -> None:
        """Record one completed HTTP request (any status)."""
        self.requests += 1
        self.total_latency_seconds += latency_seconds
        self.bytes_downloaded += num_bytes

    def record_failure(self) -> None:
        """Record a transport/timeout failure (no HTTP response received)."""
        self.failures += 1

    def record_retry(self) -> None:
        """Record that a request was retried."""
        self.retries += 1

    def record_page(self, count: int = 1) -> None:
        """Record that a page of results was retrieved (used by paginators)."""
        self.pages_retrieved += count

    @property
    def average_latency_seconds(self) -> float:
        """Mean latency across recorded requests (0.0 when none)."""
        return self.total_latency_seconds / self.requests if self.requests else 0.0

    def merge(self, other: RequestMetrics) -> None:
        """Fold another metrics object's counters into this one."""
        self.requests += other.requests
        self.failures += other.failures
        self.retries += other.retries
        self.total_latency_seconds += other.total_latency_seconds
        self.bytes_downloaded += other.bytes_downloaded
        self.pages_retrieved += other.pages_retrieved

    def to_dict(self) -> dict[str, float]:
        """Serialize for structured logging / sync history."""
        return {
            "requests": self.requests,
            "failures": self.failures,
            "retries": self.retries,
            "total_latency_seconds": round(self.total_latency_seconds, 6),
            "average_latency_seconds": round(self.average_latency_seconds, 6),
            "bytes_downloaded": self.bytes_downloaded,
            "pages_retrieved": self.pages_retrieved,
        }
