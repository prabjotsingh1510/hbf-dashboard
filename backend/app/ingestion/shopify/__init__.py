"""Shopify ingestion jobs (Admin API).

:class:`ShopifyStreamingJob` is the reusable streaming abstraction for Shopify's cursor-paginated
endpoints — an additive extension of ``BaseIngestionJob`` that adds per-page transactions, durable
checkpoints, and resume (ADR-021). :class:`ShopifyPerOrderJob` extends it again for the entities
Shopify only serves per order (refunds, transactions). :class:`ShopifyConnector` runs every job in
dependency order.
"""

from app.ingestion.shopify.collections_job import ShopifyCollectionsJob
from app.ingestion.shopify.config import ShopifyConnectorConfig
from app.ingestion.shopify.connector import ENTITIES, JOB_ORDER, ShopifyConnector
from app.ingestion.shopify.customers_job import ShopifyCustomersJob
from app.ingestion.shopify.inventory_job import ShopifyInventoryJob
from app.ingestion.shopify.orders_job import ShopifyOrdersJob
from app.ingestion.shopify.per_order_job import ShopifyPerOrderJob
from app.ingestion.shopify.products_job import ShopifyProductsJob
from app.ingestion.shopify.refunds_job import ShopifyRefundsJob
from app.ingestion.shopify.streaming_job import ShopifyStreamingJob
from app.ingestion.shopify.transactions_job import ShopifyTransactionsJob

__all__ = [
    "ENTITIES",
    "JOB_ORDER",
    "ShopifyCollectionsJob",
    "ShopifyConnector",
    "ShopifyConnectorConfig",
    "ShopifyCustomersJob",
    "ShopifyInventoryJob",
    "ShopifyOrdersJob",
    "ShopifyPerOrderJob",
    "ShopifyProductsJob",
    "ShopifyRefundsJob",
    "ShopifyStreamingJob",
    "ShopifyTransactionsJob",
]
