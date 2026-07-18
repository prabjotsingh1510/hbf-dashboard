"""Data Transfer Objects — the typed boundary between external payloads and ORM models.

Generic infrastructure (:class:`BaseDTO`, :class:`TimestampDTO`, :class:`AuditDTO`) plus placeholder
per-platform DTOs. DTOs validate and (de)serialize; they contain no database or business logic.
"""

from app.dto.base import AuditDTO, BaseDTO, TimestampDTO
from app.dto.google import GoogleCampaignDTO, GoogleInsightDTO
from app.dto.meta import MetaCampaignDTO, MetaInsightDTO
from app.dto.placeholders import (
    AmazonPlaceholderDTO,
    BlinkitPlaceholderDTO,
    FirstCryPlaceholderDTO,
)
from app.dto.shopify import (
    ShopifyCollectionDTO,
    ShopifyCustomerDTO,
    ShopifyInventoryLevelDTO,
    ShopifyOrderDTO,
    ShopifyProductDTO,
)

__all__ = [
    "AmazonPlaceholderDTO",
    "AuditDTO",
    "BaseDTO",
    "BlinkitPlaceholderDTO",
    "FirstCryPlaceholderDTO",
    "GoogleCampaignDTO",
    "GoogleInsightDTO",
    "MetaCampaignDTO",
    "MetaInsightDTO",
    "ShopifyCollectionDTO",
    "ShopifyCustomerDTO",
    "ShopifyInventoryLevelDTO",
    "ShopifyOrderDTO",
    "ShopifyProductDTO",
    "TimestampDTO",
]
