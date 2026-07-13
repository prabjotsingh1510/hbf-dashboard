"""Reference model: currency (ISO-4217)."""

from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, TimestampMixin


class Currency(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin):
    """A currency; the source of truth for money-column currencies across the model."""

    __tablename__ = "currency"
    __table_args__ = (
        {"schema": SCHEMA_REF, "comment": "ISO-4217 currencies referenced by money-bearing facts."},
    )

    code: Mapped[str] = mapped_column(String(3), unique=True)  # ISO-4217, e.g. INR
    name: Mapped[str] = mapped_column(String(64))
    symbol: Mapped[str | None] = mapped_column(String(8), nullable=True)
    minor_unit: Mapped[int] = mapped_column(default=2)  # decimal places

    def __repr__(self) -> str:
        return f"<Currency id={self.id} code={self.code!r}>"
