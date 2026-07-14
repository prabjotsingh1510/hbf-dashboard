"""Base DTO infrastructure (Pydantic v2).

DTOs are the boundary type between an external API payload and our ORM models. A connector parses
its API response into DTOs (validation happens here), a mapper turns DTOs into model rows, and a
repository persists them. Models never leave the persistence layer as DTOs and DTOs never touch the
database — that separation is the whole point of this layer.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict


class BaseDTO(BaseModel):
    """Common base for all DTOs.

    * ``from_attributes=True`` — enables ``model_validate(orm_object)`` for model -> DTO conversion.
    * ``extra="ignore"`` — external APIs add fields over time; tolerate unknown keys rather than fail.
    * ``str_strip_whitespace=True`` — normalize incidental whitespace from source payloads.
    * ``populate_by_name=True`` — allow constructing by field name even when an alias is defined.
    """

    model_config = ConfigDict(
        from_attributes=True,
        extra="ignore",
        str_strip_whitespace=True,
        populate_by_name=True,
    )

    @classmethod
    def from_model(cls, obj: Any) -> Self:
        """Build a DTO from an ORM model instance (or any attribute-bearing object)."""
        return cls.model_validate(obj)

    def to_dict(self, *, exclude_none: bool = False) -> dict[str, Any]:
        """Serialize to a plain ``dict`` (the canonical DTO serialization entry point)."""
        return self.model_dump(exclude_none=exclude_none)

    def to_json(self, *, exclude_none: bool = False) -> str:
        """Serialize to a JSON string."""
        return self.model_dump_json(exclude_none=exclude_none)


class TimestampDTO(BaseDTO):
    """Mixin DTO carrying our database row-lifecycle timestamps (mirrors ``TimestampMixin``)."""

    created_at: datetime | None = None
    updated_at: datetime | None = None


class AuditDTO(TimestampDTO):
    """Adds the human-audit fields (mirrors ``AuditMixin``).

    Justified for DTOs of admin-maintained reference tables (brand, category, marketplace/campaign
    mappings) so those fields round-trip through the DTO boundary. Machine-ingested raw/analytics
    DTOs use :class:`BaseDTO` or :class:`TimestampDTO` instead.
    """

    created_by: str | None = None
    updated_by: str | None = None
