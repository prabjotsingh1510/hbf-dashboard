"""Reference model: country (ISO-3166)."""

from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.constants import SCHEMA_REF
from app.db.base import Base
from app.db.mixins import AuditMixin, IntegerPrimaryKeyMixin, TimestampMixin


class Country(Base, IntegerPrimaryKeyMixin, TimestampMixin, AuditMixin):
    """A country; referenced by customers for geographic analytics."""

    __tablename__ = "country"
    __table_args__ = (
        {"schema": SCHEMA_REF, "comment": "ISO-3166 countries referenced by customers."},
    )

    iso2: Mapped[str] = mapped_column(String(2), unique=True)  # ISO-3166 alpha-2
    iso3: Mapped[str | None] = mapped_column(String(3), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(128))

    def __repr__(self) -> str:
        return f"<Country id={self.id} iso2={self.iso2!r}>"
