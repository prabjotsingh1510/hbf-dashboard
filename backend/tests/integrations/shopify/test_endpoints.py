"""Tests for the Shopify endpoint registry."""

from __future__ import annotations

from app.integrations.shopify import ShopifyEndpoints, ShopifyResource


def test_top_level_paths_are_versioned() -> None:
    ep = ShopifyEndpoints("2024-01")
    assert ep.orders == "/admin/api/2024-01/orders.json"
    assert ep.customers == "/admin/api/2024-01/customers.json"
    assert ep.products == "/admin/api/2024-01/products.json"
    assert ep.inventory_levels == "/admin/api/2024-01/inventory_levels.json"
    assert ep.collections == "/admin/api/2024-01/custom_collections.json"


def test_nested_paths() -> None:
    ep = ShopifyEndpoints("2024-01")
    assert ep.refunds(123) == "/admin/api/2024-01/orders/123/refunds.json"
    assert ep.transactions(123) == "/admin/api/2024-01/orders/123/transactions.json"


def test_placeholders() -> None:
    ep = ShopifyEndpoints("2024-01")
    assert ep.graphql == "/admin/api/2024-01/graphql.json"
    assert ep.shopifyql == ep.graphql


def test_api_version_changes_all_paths() -> None:
    assert ShopifyEndpoints("2025-04").orders == "/admin/api/2025-04/orders.json"


def test_top_level_paths_mapping() -> None:
    paths = ShopifyEndpoints("2024-01").top_level_paths()
    assert set(paths) == {
        ShopifyResource.ORDERS.value,
        ShopifyResource.CUSTOMERS.value,
        ShopifyResource.PRODUCTS.value,
        ShopifyResource.INVENTORY_LEVELS.value,
        ShopifyResource.COLLECTIONS.value,
    }
    assert all("/admin/api/2024-01/" in path for path in paths.values())
