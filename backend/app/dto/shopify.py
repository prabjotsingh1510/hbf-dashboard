"""Placeholder Shopify DTOs.

These establish the class + inheritance so mappers and connectors can be written against a stable
type in later milestones. Fields cover the primary external identifiers plus a ``raw_payload``
catch-all; the full field set is finalized when the Shopify connector is built. No API logic here.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.dto.base import BaseDTO


class ShopifyOrderDTO(BaseDTO):
    """Placeholder DTO for a Shopify order (finalized in the Shopify connector milestone)."""

    shopify_order_id: int
    order_number: str | None = None
    shopify_customer_id: int | None = None
    email: str | None = None
    financial_status: str | None = None
    fulfillment_status: str | None = None
    currency: str | None = None
    total_price: Decimal | None = None
    raw_payload: dict[str, Any] | None = None


class ShopifyCustomerDTO(BaseDTO):
    """Placeholder DTO for a Shopify customer (finalized in the Shopify connector milestone)."""

    shopify_customer_id: int
    email: str | None = None
    phone: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    raw_payload: dict[str, Any] | None = None


class ShopifyProductDTO(BaseDTO):
    """Placeholder DTO for a Shopify product (finalized in the Shopify connector milestone)."""

    shopify_product_id: int
    title: str | None = None
    handle: str | None = None
    status: str | None = None
    raw_payload: dict[str, Any] | None = None
