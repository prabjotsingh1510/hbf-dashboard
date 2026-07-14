"""Self-contained test fixtures model.

The data-access layer is generic, so the tests exercise it against a tiny throwaway model on its own
declarative base (its own MetaData) using portable column types. This keeps the tests independent of
the real (PostgreSQL-specific) schema and runnable on SQLite, while still using the real mixins,
DTO base, and mapper base.
"""

from __future__ import annotations

from sqlalchemy import BigInteger, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.mixins import TimestampMixin
from app.dto.base import BaseDTO
from app.exceptions import ValidationException
from app.mappers.base import BaseMapper


class SupportBase(DeclarativeBase):
    """Isolated declarative base so only the test model's table is created."""


class Widget(SupportBase, TimestampMixin):
    """A minimal model with a surrogate PK, a unique external id, and a couple of fields.

    The PK uses ``BigInteger().with_variant(Integer, "sqlite")`` so it autoincrements on SQLite too
    (a plain ``BIGINT`` PK does not alias SQLite's rowid). Production models use the real
    ``IntegerPrimaryKeyMixin`` (BIGINT identity), verified against PostgreSQL in Milestone 3; this
    variant is a test-only portability shim and does not touch production code.
    """

    __tablename__ = "widget"
    __table_args__ = (UniqueConstraint("external_id", name="uq_widget_external_id"),)

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
        sort_order=-100,
    )
    external_id: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(128))
    value: Mapped[int] = mapped_column(Integer, default=0)


class WidgetDTO(BaseDTO):
    """DTO mirroring :class:`Widget`'s business fields."""

    external_id: str
    name: str
    value: int = 0


class WidgetMapper(BaseMapper[WidgetDTO, Widget]):
    """Concrete mapper used to exercise the generic mapper infrastructure."""

    def to_model(self, dto: WidgetDTO) -> Widget:
        return Widget(external_id=dto.external_id, name=dto.name, value=dto.value)

    def to_dto(self, model: Widget) -> WidgetDTO:
        return WidgetDTO.from_model(model)

    def validate_dto(self, dto: WidgetDTO) -> None:
        if dto.value < 0:
            raise ValidationException(f"value must be >= 0, got {dto.value}")
