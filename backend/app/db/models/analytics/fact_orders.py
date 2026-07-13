"""Analytics model: fact_orders (cleaned, order-grain facts)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import SCHEMA_ANALYTICS
from app.db.base import Base
from app.db.enums import OrderStatus, order_status_enum
from app.db.mixins import IntegerPrimaryKeyMixin, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.analytics.fact_customers import FactCustomer
    from app.db.models.reference.currency import Currency
    from app.db.models.reference.marketplace import Marketplace


class FactOrder(Base, IntegerPrimaryKeyMixin, TimestampMixin):
    """One row per cleaned order.

    Monetary columns are cleaned per-order *values* (not aggregates): revenue KPIs such as total
    revenue, AOV, or blended ROAS are computed from these rows on demand, never stored. ``status``
    is the normalized cleaning classification; ``refunded_amount`` captures partial refunds so refund
    handling stays orthogonal to the lifecycle state.
    """

    __tablename__ = "fact_orders"
    __table_args__ = (
        UniqueConstraint(
            "marketplace_id", "external_order_id", name="uq_fact_orders_marketplace_external"
        ),
        CheckConstraint("gross_amount >= 0", name="gross_non_negative"),
        CheckConstraint("discount_amount >= 0", name="discount_non_negative"),
        CheckConstraint("tax_amount >= 0", name="tax_non_negative"),
        CheckConstraint("shipping_amount >= 0", name="shipping_non_negative"),
        CheckConstraint("refunded_amount >= 0", name="refunded_non_negative"),
        {"schema": SCHEMA_ANALYTICS, "comment": "Cleaned order-grain facts (per-order values, no KPIs)."},
    )

    marketplace_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ref.marketplace.id", ondelete="RESTRICT"), index=True
    )
    customer_id: Mapped[int | None] = mapped_column(
        BigInteger,
        ForeignKey("analytics.fact_customers.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    currency_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("ref.currency.id", ondelete="RESTRICT"), index=True
    )
    external_order_id: Mapped[str] = mapped_column(String(64), index=True)
    order_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[OrderStatus] = mapped_column(order_status_enum, index=True)
    is_new_customer: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())
    placed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    order_date: Mapped[date] = mapped_column(Date, index=True)

    gross_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    shipping_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    refunded_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    net_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    marketplace: Mapped[Marketplace] = relationship(back_populates="orders")
    customer: Mapped[FactCustomer | None] = relationship(back_populates="orders")
    currency: Mapped[Currency] = relationship()

    def __repr__(self) -> str:
        return (
            f"<FactOrder id={self.id} external_order_id={self.external_order_id!r} "
            f"status={self.status}>"
        )
