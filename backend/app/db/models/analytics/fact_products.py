"""Analytics model: fact_products (canonical, cleaned product)."""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_ANALYTICS
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.reference.brand import Brand
    from app.db.models.reference.currency import Currency
    from app.db.models.reference.marketplace import Marketplace
    from app.db.models.reference.marketplace_mapping import MarketplaceMapping
    from app.db.models.reference.product_category import ProductCategory


class FactProduct(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Canonical product master attributes only.

    Stores NO performance metrics (units sold, revenue, refund rate). Those are KPIs computed on
    demand from orders/refunds — never persisted here.
    """

    __tablename__ = "fact_products"
    __table_args__ = (
        UniqueConstraint(
            "marketplace_id", "external_product_id", name="uq_fact_products_marketplace_external"
        ),
        {"schema": SCHEMA_ANALYTICS, "comment": "Canonical product master attributes (no KPIs)."},
    )

    marketplace_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ref.marketplace.id", ondelete="RESTRICT"), index=True
    )
    brand_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ref.brand.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("ref.product_category.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    currency_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ref.currency.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    external_product_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(512))
    sku: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)

    marketplace: Mapped[Marketplace] = relationship(back_populates="products")
    brand: Mapped[Brand | None] = relationship(back_populates="products")
    category: Mapped[ProductCategory | None] = relationship(back_populates="products")
    currency: Mapped[Currency | None] = relationship()
    marketplace_mappings: Mapped[list[MarketplaceMapping]] = relationship(
        back_populates="product"
    )

    def __repr__(self) -> str:
        return f"<FactProduct id={self.id} sku={self.sku!r} title={self.title!r}>"
