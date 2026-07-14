"""Base connector — orchestrates a platform's ingestion jobs.

A connector groups the jobs for one platform and runs them, aggregating a :class:`SyncSummary`.
Subclasses implement ``name`` and ``build_jobs``; :meth:`run` is reusable. No API calls are made in
this milestone — connectors are implemented in their own milestones.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.ingestion.base_job import BaseIngestionJob
from app.ingestion.config import ConnectorConfig
from app.ingestion.results import SyncSummary


class BaseConnector(ABC):
    """Base class for every platform connector."""

    def __init__(self, session: Session, config: ConnectorConfig) -> None:
        self.session = session
        self.config = config

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable connector name (e.g. 'Shopify')."""

    @abstractmethod
    def build_jobs(self) -> Sequence[BaseIngestionJob[Any]]:
        """Return the ingestion jobs this connector runs, in execution order."""

    def run(self) -> SyncSummary:
        """Execute each job and aggregate the results into a :class:`SyncSummary`."""
        logger.info("Running connector '{}' (source={}).", self.name, self.config.source)
        summary = SyncSummary(source=self.config.source)
        for job in self.build_jobs():
            summary.add(job.execute())
        logger.info(
            "Connector '{}' finished with status {}.", self.name, summary.status.value
        )
        return summary
