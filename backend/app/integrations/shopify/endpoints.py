"""Shopify endpoint registry — the single source of truth for Admin API paths.

No Shopify URL is hardcoded anywhere else in the project; everything goes through
:class:`ShopifyEndpoints`, which builds versioned paths. Paths are relative to the store base URL
(``https://<store>.myshopify.com``); the client supplies the host.
"""

from __future__ import annotations

import enum


class ShopifyResource(enum.Enum):
    """Top-level REST resources this connector reads (used to iterate in the orchestrator/dry-run)."""

    ORDERS = "orders"
    CUSTOMERS = "customers"
    PRODUCTS = "products"
    REFUNDS = "refunds"
    TRANSACTIONS = "transactions"
    INVENTORY_LEVELS = "inventory_levels"
    COLLECTIONS = "collections"


class ShopifyEndpoints:
    """Builds versioned Admin API paths for a given API version."""

    def __init__(self, api_version: str) -> None:
        self._api_version = api_version
        self._prefix = f"/admin/api/{api_version}"

    @property
    def api_version(self) -> str:
        return self._api_version

    # --- REST resources (top level) ---
    @property
    def orders(self) -> str:
        return f"{self._prefix}/orders.json"

    @property
    def customers(self) -> str:
        return f"{self._prefix}/customers.json"

    @property
    def products(self) -> str:
        return f"{self._prefix}/products.json"

    @property
    def inventory_levels(self) -> str:
        """Stock per item per location.

        Shopify rejects this endpoint unless the request filters by ``location_ids`` or
        ``inventory_item_ids`` (max 50 each), so callers pair it with :attr:`locations`.
        """
        return f"{self._prefix}/inventory_levels.json"

    @property
    def locations(self) -> str:
        """Store locations — the ids ``inventory_levels`` must be filtered by."""
        return f"{self._prefix}/locations.json"

    @property
    def collections(self) -> str:
        # Shopify has custom_collections and smart_collections; custom is the common case.
        return f"{self._prefix}/custom_collections.json"

    # --- REST resources (nested under an order) ---
    def refunds(self, order_id: int | str) -> str:
        return f"{self._prefix}/orders/{order_id}/refunds.json"

    def transactions(self, order_id: int | str) -> str:
        return f"{self._prefix}/orders/{order_id}/transactions.json"

    # --- Placeholders (reserved; not used in this milestone) ---
    @property
    def graphql(self) -> str:
        """GraphQL Admin API endpoint (reserved for future use)."""
        return f"{self._prefix}/graphql.json"

    @property
    def shopifyql(self) -> str:
        """ShopifyQL runs over the GraphQL endpoint; reserved for future use."""
        return self.graphql

    def top_level_paths(self) -> dict[str, str]:
        """Return the top-level (non-nested) resource paths, keyed by resource name."""
        return {
            ShopifyResource.ORDERS.value: self.orders,
            ShopifyResource.CUSTOMERS.value: self.customers,
            ShopifyResource.PRODUCTS.value: self.products,
            ShopifyResource.INVENTORY_LEVELS.value: self.inventory_levels,
            ShopifyResource.COLLECTIONS.value: self.collections,
        }
