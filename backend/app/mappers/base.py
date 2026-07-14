"""Generic mapper infrastructure (DTO <-> model).

A mapper is the single place that knows how one platform's DTO corresponds to an ORM model. Every
future platform mapper subclasses :class:`BaseMapper` and implements ``to_model`` / ``to_dto``; the
bulk helpers, error collection, validation hook, and "DTO -> column-dict row" conversion (for the
repository's bulk paths) are all inherited.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

from sqlalchemy.orm import DeclarativeBase

from app.dto.base import BaseDTO
from app.exceptions import MappingException

DTOT = TypeVar("DTOT", bound=BaseDTO)
ModelT = TypeVar("ModelT", bound=DeclarativeBase)
ItemT = TypeVar("ItemT")


@dataclass(frozen=True)
class MappingFailure:
    """One item that could not be mapped, with its position and the reason."""

    index: int
    error: str
    source: Any


@dataclass
class BulkMappingResult(Generic[ItemT]):
    """Outcome of a bulk mapping: the successfully mapped items and any per-item failures."""

    items: list[ItemT] = field(default_factory=list)
    failures: list[MappingFailure] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when nothing failed."""
        return not self.failures

    @property
    def success_count(self) -> int:
        return len(self.items)

    @property
    def failure_count(self) -> int:
        return len(self.failures)


class BaseMapper(ABC, Generic[DTOT, ModelT]):
    """Base class for all DTO <-> model mappers."""

    @abstractmethod
    def to_model(self, dto: DTOT) -> ModelT:
        """Convert a single DTO into a new (unpersisted) model instance."""

    @abstractmethod
    def to_dto(self, model: ModelT) -> DTOT:
        """Convert a single model instance into a DTO."""

    def validate_dto(self, dto: DTOT) -> None:
        """Validation hook run before ``to_model`` in bulk mapping.

        Default is a no-op. Override to enforce cross-field/domain rules, raising
        :class:`~app.exceptions.ValidationException` (or any exception) to reject the item.
        """

    def to_models(
        self, dtos: Sequence[DTOT], *, collect_errors: bool = True
    ) -> BulkMappingResult[ModelT]:
        """Map many DTOs to models, collecting per-item failures (or raising if disabled)."""
        result: BulkMappingResult[ModelT] = BulkMappingResult()
        for index, dto in enumerate(dtos):
            try:
                self.validate_dto(dto)
                result.items.append(self.to_model(dto))
            except Exception as exc:  # noqa: BLE001 - intentional: aggregate per-item errors
                if not collect_errors:
                    raise MappingException(
                        f"Failed to map DTO at index {index}: {exc}", detail={"index": index}
                    ) from exc
                result.failures.append(MappingFailure(index=index, error=str(exc), source=dto))
        return result

    def to_dtos(
        self, models: Sequence[ModelT], *, collect_errors: bool = True
    ) -> BulkMappingResult[DTOT]:
        """Map many models to DTOs, collecting per-item failures (or raising if disabled)."""
        result: BulkMappingResult[DTOT] = BulkMappingResult()
        for index, model in enumerate(models):
            try:
                result.items.append(self.to_dto(model))
            except Exception as exc:  # noqa: BLE001 - intentional: aggregate per-item errors
                if not collect_errors:
                    raise MappingException(
                        f"Failed to map model at index {index}: {exc}", detail={"index": index}
                    ) from exc
                result.failures.append(MappingFailure(index=index, error=str(exc), source=model))
        return result

    def to_rows(self, dtos: Sequence[DTOT]) -> list[dict[str, Any]]:
        """Map DTOs to column-value dict rows for ``bulk_insert`` / ``bulk_upsert``.

        Reuses ``to_model`` so the DTO -> column translation lives in exactly one place.
        """
        return [self.model_to_row(self.to_model(dto)) for dto in dtos]

    @staticmethod
    def model_to_row(model: DeclarativeBase) -> dict[str, Any]:
        """Extract set (non-None) mapped column values from a model instance.

        None-valued columns are omitted so database defaults and nullability apply on insert, and so
        a partial payload never overwrites an existing value with NULL during an upsert.
        """
        row: dict[str, Any] = {}
        for column in model.__table__.columns:
            value = getattr(model, column.name, None)
            if value is not None:
                row[column.name] = value
        return row
