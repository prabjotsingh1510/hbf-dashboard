"""Reference model: marketplace_mapping (internal product <-> per-marketplace product id)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, SoftDeleteMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_products import FactProduct
    from app.db.models.reference.marketplace import Marketplace


class MarketplaceMapping(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin, SoftDeleteMixin):
    """Maps one internal product to its external product id on a specific marketplace.

    The FK to ``analytics.fact_products`` is a deliberate cross-schema reference: this mapping *is* a
    bridge from an internal product to its marketplace identities, so it must point at the canonical
    product row. ``ON DELETE RESTRICT`` protects that referential integrity.
    """

    __tablename__ = "marketplace_mapping"
    __table_args__ = (
        UniqueConstraint(
            "marketplace_id",
            "external_product_id",
            name="uq_marketplace_mapping_marketplace_external",
        ),
        {"schema": SCHEMA_REF, "comment": "Internal product <-> per-marketplace external product id."},
    )

    marketplace_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ref.marketplace.id", ondelete="RESTRICT"), index=True
    )
    product_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("analytics.fact_products.id", ondelete="RESTRICT"), index=True
    )
    external_product_id: Mapped[str] = mapped_column(String(128), index=True)

    marketplace: Mapped[Marketplace] = relationship(back_populates="mappings")
    product: Mapped[FactProduct] = relationship(back_populates="marketplace_mappings")

    def __repr__(self) -> str:
        return (
            f"<MarketplaceMapping id={self.id} marketplace_id={self.marketplace_id} "
            f"external_product_id={self.external_product_id!r}>"
        )
