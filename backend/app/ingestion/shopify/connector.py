"""Shopify connector — the single entry point that runs the Shopify jobs in order.

This class contributes **only ordering and wiring**. Execution, aggregation into a
:class:`~app.ingestion.results.SyncSummary`, and per-entity failure isolation all come from
:meth:`~app.ingestion.base_connector.BaseConnector.run`, which is inherited unchanged; every job's
streaming, checkpointing, resume, retry and metrics come from :class:`ShopifyStreamingJob`. There is
no orchestration logic here to duplicate.

**The order is a dependency graph, not a preference.**

``orders`` runs first because ``raw_shopify_refunds.order_id`` and
``raw_shopify_transactions.order_id`` are NOT NULL foreign keys to ``raw_shopify_orders.id`` — the
children are unwritable until their orders exist. ``customers`` runs after ``orders`` so its full
payload UPSERTs over the stubs orders inserted (those go in DO NOTHING, so the reverse order would
merely delay completeness, never corrupt it). Products, collections and inventory have no
cross-entity dependency and sit in the middle where they are cheap to run.

One job failing does not abort the rest: ``BaseConnector.run`` collects each ``SyncResult``, so the
summary reports PARTIAL and every entity keeps its own checkpoint to resume from.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import Session

from app.ingestion.base_connector import BaseConnector
from app.ingestion.base_job import BaseIngestionJob
from app.ingestion.checkpoint import CheckpointStore
from app.ingestion.shopify.collections_job import ShopifyCollectionsJob
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.customers_job import ShopifyCustomersJob
from app.ingestion.shopify.inventory_job import ShopifyInventoryJob
from app.ingestion.shopify.orders_job import ShopifyOrdersJob
from app.ingestion.shopify.products_job import ShopifyProductsJob
from app.ingestion.shopify.refunds_job import ShopifyRefundsJob
from app.ingestion.shopify.transactions_job import ShopifyTransactionsJob
from app.integrations.shopify.client import ShopifyClient
from app.integrations.shopify.endpoints import ShopifyEndpoints
from app.integrations.shopify.metrics import ShopifyMetrics

#: Execution order. Dependencies first (see the module docstring); keyed by each job's `entity`.
JOB_ORDER: tuple[tuple[str, type[Any]], ...] = (
    ("orders", ShopifyOrdersJob),
    ("products", ShopifyProductsJob),
    ("collections", ShopifyCollectionsJob),
    ("inventory_levels", ShopifyInventoryJob),
    ("customers", ShopifyCustomersJob),
    ("refunds", ShopifyRefundsJob),
    ("transactions", ShopifyTransactionsJob),
)

#: Entity names selectable via `--entities`.
ENTITIES: tuple[str, ...] = tuple(entity for entity, _ in JOB_ORDER)


class ShopifyConnector(BaseConnector):
    """Runs the Shopify ingestion jobs in dependency order."""

    def __init__(
        self,
        session: Session,
        config: ShopifyConnectorConfig,
        client: ShopifyClient,
        endpoints: ShopifyEndpoints,
        *,
        entities: Sequence[str] | None = None,
        metrics: ShopifyMetrics | None = None,
        resume: bool = True,
        max_pages: int | None = None,
    ) -> None:
        super().__init__(session, config)
        self.config: ShopifyConnectorConfig = config
        self.client = client
        self.endpoints = endpoints
        #: One collector across all jobs, so a run reports connector-wide totals.
        self.metrics = metrics or ShopifyMetrics()
        self.resume = resume
        self.max_pages = max_pages
        self.entities = self._validate_entities(entities)

    @property
    def name(self) -> str:
        return "Shopify"

    def build_jobs(self) -> Sequence[BaseIngestionJob[Any]]:
        """Instantiate the selected jobs in dependency order.

        The checkpoint store is shared rather than per-job: it is keyed ``(source, entity)``, so one
        instance serves every entity without their progress ever colliding.
        """
        checkpoints = CheckpointStore(self.session)
        return [
            job_class(
                self.session,
                self.config,
                self.client,
                self.endpoints,
                checkpoints=checkpoints,
                metrics=self.metrics,
                resume=self.resume,
                max_pages=self.max_pages,
            )
            for entity, job_class in JOB_ORDER
            if entity in self.entities
        ]

    @staticmethod
    def _validate_entities(entities: Sequence[str] | None) -> tuple[str, ...]:
        """Keep the caller's selection but force it back into dependency order."""
        if entities is None:
            return ENTITIES
        unknown = sorted(set(entities) - set(ENTITIES))
        if unknown:
            raise ValueError(
                f"Unknown Shopify entities: {', '.join(unknown)}. Choose from: {', '.join(ENTITIES)}"
            )
        selected = set(entities)
        return tuple(entity for entity in ENTITIES if entity in selected)
