"""Reference model: brand (product brand dimension)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_products import FactProduct


class Brand(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """A product brand. Retireable via soft delete so historical products stay attributable."""

    __tablename__ = "brand"
    __table_args__ = (
        {"schema": SCHEMA_REF, "comment": "Product brands (admin-maintained; soft-deletable)."},
    )

    name: Mapped[str] = mapped_column(String(255), unique=True)
    slug: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)

    products: Mapped[list[FactProduct]] = relationship(back_populates="brand")

    def __repr__(self) -> str:
        return f"<Brand id={self.id} name={self.name!r}>"
