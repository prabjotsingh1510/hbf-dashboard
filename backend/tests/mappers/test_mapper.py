"""Tests for the generic mapper infrastructure."""

from __future__ import annotations

import pytest

from app.exceptions import MappingException
from tests.support import Widget, WidgetDTO, WidgetMapper


def test_to_model_and_to_dto_roundtrip() -> None:
    mapper = WidgetMapper()
    dto = WidgetDTO(external_id="w-1", name="Widget", value=3)
    model = mapper.to_model(dto)
    assert isinstance(model, Widget)
    assert (model.external_id, model.name, model.value) == ("w-1", "Widget", 3)
    assert mapper.to_dto(model) == dto


def test_to_models_bulk_success() -> None:
    mapper = WidgetMapper()
    dtos = [WidgetDTO(external_id=f"w-{i}", name="N", value=i) for i in range(3)]
    result = mapper.to_models(dtos)
    assert result.ok
    assert result.success_count == 3
    assert result.failure_count == 0


def test_to_models_collects_validation_failures() -> None:
    mapper = WidgetMapper()
    dtos = [
        WidgetDTO(external_id="ok", name="N", value=1),
        WidgetDTO(external_id="bad", name="N", value=-5),  # rejected by validate_dto hook
    ]
    result = mapper.to_models(dtos)
    assert not result.ok
    assert result.success_count == 1
    assert result.failure_count == 1
    assert result.failures[0].index == 1
    assert "value must be >= 0" in result.failures[0].error


def test_to_models_raises_when_error_collection_disabled() -> None:
    mapper = WidgetMapper()
    dtos = [WidgetDTO(external_id="bad", name="N", value=-1)]
    with pytest.raises(MappingException):
        mapper.to_models(dtos, collect_errors=False)


def test_to_rows_produces_column_dicts() -> None:
    mapper = WidgetMapper()
    dtos = [WidgetDTO(external_id="w-1", name="A", value=1)]
    rows = mapper.to_rows(dtos)
    assert rows == [{"external_id": "w-1", "name": "A", "value": 1}]


def test_model_to_row_omits_none_values() -> None:
    row = WidgetMapper.model_to_row(Widget(external_id="w-1", name="A", value=2))
    # id/created_at/updated_at are unset (None) before persistence, so they are omitted.
    assert row == {"external_id": "w-1", "name": "A", "value": 2}
