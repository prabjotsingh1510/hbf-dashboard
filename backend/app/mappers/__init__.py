"""Mapper layer — DTO <-> model translation.

Exposes the generic :class:`BaseMapper` plus the bulk-mapping result types. Platform mappers
(Shopify, Meta, ...) subclass ``BaseMapper`` in later milestones.
"""

from app.mappers.base import BaseMapper, BulkMappingResult, MappingFailure

__all__ = [
    "BaseMapper",
    "BulkMappingResult",
    "MappingFailure",
]
