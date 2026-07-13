"""Reference model: marketplace (sales channel / storefront)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_customers import FactCustomer
    from app.db.models.analytics.fact_orders import FactOrder
    from app.db.models.analytics.fact_products import FactProduct
    from app.db.models.reference.marketplace_mapping import MarketplaceMapping


class Marketplace(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """A revenue-bearing sales channel (Shopify today; Amazon/Blinkit/FirstCry later)."""

    __tablename__ = "marketplace"
    __table_args__ = (
        {"schema": SCHEMA_REF, "comment": "Sales channels / storefronts; see enums.MarketplaceSlug."},
    )

    slug: Mapped[str] = mapped_column(String(32), unique=True)  # stable code, e.g. shopify
    name: Mapped[str] = mapped_column(String(128))

    mappings: Mapped[list[MarketplaceMapping]] = relationship(back_populates="marketplace")
    orders: Mapped[list[FactOrder]] = relationship(back_populates="marketplace")
    products: Mapped[list[FactProduct]] = relationship(back_populates="marketplace")
    customers: Mapped[list[FactCustomer]] = relationship(back_populates="marketplace")

    def __repr__(self) -> str:
        return f"<Marketplace id={self.id} slug={self.slug!r}>"
