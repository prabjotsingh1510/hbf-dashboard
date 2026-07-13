"""Reference model: product_category (self-referential hierarchy)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_products import FactProduct


class ProductCategory(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """A product category, optionally nested under a parent category."""

    __tablename__ = "product_category"
    __table_args__ = (
        UniqueConstraint("parent_id", "name", name="uq_product_category_parent_name"),
        {"schema": SCHEMA_REF, "comment": "Product categories (self-referential hierarchy)."},
    )

    name: Mapped[str] = mapped_column(String(255))
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ref.product_category.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    parent: Mapped[ProductCategory | None] = relationship(
        back_populates="children", remote_side="ProductCategory.id"
    )
    children: Mapped[list[ProductCategory]] = relationship(back_populates="parent")
    products: Mapped[list[FactProduct]] = relationship(back_populates="category")

    def __repr__(self) -> str:
        return f"<ProductCategory id={self.id} name={self.name!r}>"
