"""Shopify mappers.

Translates Shopify DTOs into the column dictionaries the repository layer bulk-upserts. This is the
one place the Shopify field -> raw column translation lives (ADR-007); it queries nothing and
persists nothing.

A single Shopify order payload fans out into several raw tables (order header, the customer it
references, and the line items / refunds / transactions nested inside it), so this mapper returns a
payload *per table* rather than the one-DTO-one-model shape of ``BaseMapper``. The child rows carry
their owning order's **external** id under :data:`ORDER_LINK_KEY`; the job swaps that for the
internal ``order_id`` once the order rows exist and their surrogate keys are known (ADR-002 — the
external id is never the primary key).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

from app.dto.shopify import (
    ShopifyCollectionDTO,
    ShopifyCustomerDTO,
    ShopifyInventoryLevelDTO,
    ShopifyOrderDTO,
    ShopifyProductDTO,
    ShopifyRefundDTO,
    ShopifyTransactionDTO,
)

#: Temporary key carrying a child row's owning external order id, resolved to `order_id` by the job.
ORDER_LINK_KEY = "_shopify_order_id"


def _customer_fields(dto: ShopifyCustomerDTO) -> dict[str, Any]:
    """Customer columns, independent of where the payload came from."""
    return {
        "shopify_customer_id": dto.id,
        "email": dto.email,
        "phone": dto.phone,
        "first_name": dto.first_name,
        "last_name": dto.last_name,
        "accepts_marketing": dto.accepts_marketing,
        "orders_count": dto.orders_count,
        "total_spent": dto.total_spent,
        "platform_created_at": dto.created_at,
        "source_payload": dto.raw_payload,
    }


def _refund_fields(dto: ShopifyRefundDTO) -> dict[str, Any]:
    """Refund columns *except* the owning-order link, which differs by caller.

    Shared so a refund embedded in an order and one read from ``/orders/{id}/refunds.json`` map to
    byte-identical columns — the two paths write the same table and must not drift apart.
    """
    return {
        "shopify_refund_id": dto.id,
        "amount": dto.amount,
        "reason": dto.reason,
        "processed_at": dto.processed_at,
        "source_payload": dto.raw_payload,
    }


def _transaction_fields(dto: ShopifyTransactionDTO) -> dict[str, Any]:
    """Transaction columns *except* the owning-order link (see :func:`_refund_fields`)."""
    return {
        "shopify_transaction_id": dto.id,
        "kind": dto.kind,
        "status": dto.status,
        "amount": dto.amount,
        "gateway": dto.gateway,
        "processed_at": dto.processed_at,
        "source_payload": dto.raw_payload,
    }


class ShopifyOrderMapper:
    """Maps :class:`ShopifyOrderDTO` and its nested entities to per-table upsert payloads."""

    @classmethod
    def map_orders(cls, dtos: Iterable[ShopifyOrderDTO]) -> dict[str, list[dict[str, Any]]]:
        """Fan a stream of order DTOs out into one payload list per raw table.

        Returns a dict keyed ``orders`` / ``customers`` / ``line_items`` / ``refunds`` /
        ``transactions``, each a list of column dicts ready for ``bulk_upsert``.
        """
        result: dict[str, list[dict[str, Any]]] = {
            "orders": [],
            "customers": [],
            "line_items": [],
            "refunds": [],
            "transactions": [],
        }

        for dto in dtos:
            result["orders"].append(
                {
                    "shopify_order_id": dto.id,
                    "order_number": dto.order_number,
                    "shopify_customer_id": dto.customer.id if dto.customer else None,
                    "email": dto.email,
                    "financial_status": dto.financial_status,
                    "fulfillment_status": dto.fulfillment_status,
                    "cancel_reason": dto.cancel_reason,
                    "currency": dto.currency,
                    "total_price": dto.total_price,
                    "subtotal_price": dto.subtotal_price,
                    "total_discounts": dto.total_discounts,
                    "total_tax": dto.total_tax,
                    "total_shipping": dto.total_shipping,
                    "tags": dto.tags,
                    "processed_at": dto.processed_at,
                    "platform_created_at": dto.created_at,
                    "platform_updated_at": dto.updated_at,
                    "source_payload": dto.raw_payload,
                }
            )

            if dto.customer:
                result["customers"].append(_customer_fields(dto.customer))

            for line_item in dto.line_items:
                result["line_items"].append(
                    {
                        "shopify_line_item_id": line_item.id,
                        ORDER_LINK_KEY: dto.id,
                        "shopify_product_id": line_item.product_id,
                        "shopify_variant_id": line_item.variant_id,
                        "title": line_item.title,
                        "sku": line_item.sku,
                        "quantity": line_item.quantity,
                        "price": line_item.price,
                        "total_discount": line_item.total_discount,
                        "source_payload": line_item.raw_payload,
                    }
                )

            for refund in dto.refunds:
                result["refunds"].append({**_refund_fields(refund), ORDER_LINK_KEY: dto.id})

            for transaction in dto.transactions:
                result["transactions"].append(
                    {**_transaction_fields(transaction), ORDER_LINK_KEY: dto.id}
                )

        return result


class ShopifyCustomerMapper:
    """Maps :class:`ShopifyCustomerDTO` to ``raw.raw_shopify_customers`` rows.

    Used by the dedicated customers sync, which reads the **full** customer payload and is therefore
    authoritative. (Orders carry only a stub of their customer; that path inserts DO NOTHING so it can
    never overwrite what this mapper writes — see `ShopifyOrdersJob._upsert_customers`.)
    """

    @classmethod
    def to_rows(cls, dtos: Iterable[ShopifyCustomerDTO]) -> list[dict[str, Any]]:
        return [_customer_fields(dto) for dto in dtos]


class ShopifyRefundMapper:
    """Maps :class:`ShopifyRefundDTO` to ``raw.raw_shopify_refunds`` rows for a known order."""

    @classmethod
    def to_rows(cls, dtos: Iterable[ShopifyRefundDTO], *, order_id: int) -> list[dict[str, Any]]:
        """``order_id`` is the owning order's **internal** surrogate key, resolved by the job."""
        return [{**_refund_fields(dto), "order_id": order_id} for dto in dtos]


class ShopifyTransactionMapper:
    """Maps :class:`ShopifyTransactionDTO` to ``raw.raw_shopify_transactions`` rows."""

    @classmethod
    def to_rows(
        cls, dtos: Iterable[ShopifyTransactionDTO], *, order_id: int
    ) -> list[dict[str, Any]]:
        """``order_id`` is the owning order's **internal** surrogate key, resolved by the job."""
        return [{**_transaction_fields(dto), "order_id": order_id} for dto in dtos]


class ShopifyProductMapper:
    """Maps :class:`ShopifyProductDTO` to ``raw.raw_shopify_products`` rows."""

    @classmethod
    def to_rows(cls, dtos: Iterable[ShopifyProductDTO]) -> list[dict[str, Any]]:
        return [
            {
                "shopify_product_id": dto.id,
                "title": dto.title,
                "handle": dto.handle,
                "product_type": dto.product_type,
                "vendor": dto.vendor,
                "status": dto.status,
                "source_payload": dto.raw_payload,
            }
            for dto in dtos
        ]


class ShopifyCollectionMapper:
    """Maps :class:`ShopifyCollectionDTO` to ``raw.raw_shopify_collections`` rows."""

    @classmethod
    def to_rows(
        cls, dtos: Iterable[ShopifyCollectionDTO], *, collection_type: str
    ) -> list[dict[str, Any]]:
        """``collection_type`` ('custom'/'smart') is supplied by the job.

        Shopify does not put it in the payload — a collection's flavour is implied by the endpoint it
        came from, so the caller that chose the endpoint is the only thing that actually knows it.
        """
        return [
            {
                "shopify_collection_id": dto.id,
                "title": dto.title,
                "handle": dto.handle,
                "collection_type": collection_type,
                "source_payload": dto.raw_payload,
            }
            for dto in dtos
        ]


class ShopifyInventoryLevelMapper:
    """Maps :class:`ShopifyInventoryLevelDTO` to ``raw.raw_shopify_inventory_levels`` rows."""

    @classmethod
    def to_rows(
        cls, dtos: Iterable[ShopifyInventoryLevelDTO], *, snapshot_date: date
    ) -> list[dict[str, Any]]:
        """``snapshot_date`` is supplied by the job, not the payload.

        Inventory is a snapshot table: Shopify reports only *current* stock, so the date the reading
        was taken is ours to stamp. It completes the ``(item, location, date)`` business key, which is
        what lets one row per item per location per day accumulate into history.

        ``shopify_variant_id`` is deliberately left unset — Shopify keys inventory by
        ``inventory_item_id`` and only the product payload knows which variant that belongs to.
        Resolving it is the transform layer's job, not raw ingestion's.
        """
        return [
            {
                "shopify_inventory_item_id": dto.inventory_item_id,
                "location_id": dto.location_id,
                "snapshot_date": snapshot_date,
                "available": dto.available,
                "source_payload": dto.raw_payload,
            }
            for dto in dtos
        ]
