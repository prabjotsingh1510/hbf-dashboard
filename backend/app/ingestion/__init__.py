"""Ingestion layer — reusable connector framework (fetch -> map -> upsert -> history).

This package provides the reusable abstractions every connector builds on:

* :class:`ConnectorConfig` — operational settings.
* :class:`BaseConnector` / :class:`BaseIngestionJob` — orchestration + the per-entity sync skeleton.
* :class:`SyncStatistics` / :class:`SyncResult` / :class:`SyncSummary` — run bookkeeping.
* :class:`SyncHistoryRecorder` — writes ``system.etl_runs`` / ``system.api_sync_logs`` automatically.

Concrete connectors (Shopify, Meta, Google, ...) live in the sub-packages and are implemented in
their own milestones. By design they only INSERT or UPSERT into the immutable ``raw`` layer.
"""

from app.ingestion.base_connector import BaseConnector
from app.ingestion.base_job import BaseIngestionJob
from app.ingestion.config import ConnectorConfig
from app.ingestion.results import SyncResult, SyncStatistics, SyncSummary
from app.ingestion.sync_history import SyncHistoryRecorder

__all__ = [
    "BaseConnector",
    "BaseIngestionJob",
    "ConnectorConfig",
    "SyncHistoryRecorder",
    "SyncResult",
    "SyncStatistics",
    "SyncSummary",
]
