"""Analytics model: fact_customers (canonical, cleaned customer)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_ANALYTICS
from app.db.base import Base
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_orders import FactOrder
    from app.db.models.reference.country import Country
    from app.db.models.reference.marketplace import Marketplace


class FactCustomer(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """Canonical customer identity and attributes only.

    Deliberately stores NO aggregates (order counts, lifetime spend, …). Those are KPIs and are
    always computed on demand from ``fact_orders`` — never persisted here.
    """

    __tablename__ = "fact_customers"
    __table_args__ = (
        UniqueConstraint(
            "marketplace_id", "external_customer_id", name="uq_fact_customers_marketplace_external"
        ),
        {"schema": SCHEMA_ANALYTICS, "comment": "Canonical customer identity/attributes (no KPIs)."},
    )

    marketplace_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ref.marketplace.id", ondelete="RESTRICT"), index=True
    )
    country_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("ref.country.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    external_customer_id: Mapped[str] = mapped_column(String(64), index=True)
    identity_hash: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    accepts_marketing: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=false()
    )
    first_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    marketplace: Mapped[Marketplace] = relationship(back_populates="customers")
    country: Mapped[Country | None] = relationship()
    orders: Mapped[list[FactOrder]] = relationship(back_populates="customer")

    def __repr__(self) -> str:
        return f"<FactCustomer id={self.id} external_customer_id={self.external_customer_id!r}>"
