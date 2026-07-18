"""Tests for DTO serialization / deserialization / validation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.dto import AuditDTO, ShopifyOrderDTO, TimestampDTO
from tests.support import Widget, WidgetDTO


def test_to_dict_and_to_json_roundtrip() -> None:
    dto = WidgetDTO(external_id="w-1", name="Widget", value=5)
    assert dto.to_dict() == {"external_id": "w-1", "name": "Widget", "value": 5}
    assert '"external_id":"w-1"' in dto.to_json().replace(" ", "")


def test_from_model_reads_orm_attributes() -> None:
    widget = Widget(external_id="w-2", name="From ORM", value=9)
    dto = WidgetDTO.from_model(widget)
    assert dto.external_id == "w-2"
    assert dto.name == "From ORM"
    assert dto.value == 9


def test_extra_fields_are_ignored() -> None:
    # External payloads add fields over time; BaseDTO tolerates unknown keys.
    dto = WidgetDTO.model_validate(
        {"external_id": "w-3", "name": "N", "value": 1, "unexpected": "ignored"}
    )
    assert not hasattr(dto, "unexpected")


def test_strings_are_stripped() -> None:
    dto = WidgetDTO(external_id="  w-4  ", name="  spaced  ", value=0)
    assert dto.external_id == "w-4"
    assert dto.name == "spaced"


def test_type_validation_errors() -> None:
    with pytest.raises(ValidationError):
        WidgetDTO(external_id="w-5", name="N", value="not-an-int")  # type: ignore[arg-type]


def test_timestamp_and_audit_dtos_have_optional_fields() -> None:
    ts = TimestampDTO()
    assert ts.created_at is None and ts.updated_at is None
    audit = AuditDTO(created_by="admin")
    assert audit.created_by == "admin"
    assert audit.updated_by is None


def test_shopify_order_dto_requires_its_external_id() -> None:
    """The DTO mirrors Shopify's payload, where the order's external id is ``id``.

    Translating ``id`` to the ``shopify_order_id`` column is the mapper's job (ADR-007), so the
    external id keeps the source's own name at this boundary.
    """
    order = ShopifyOrderDTO(id=123)
    assert order.id == 123
    with pytest.raises(ValidationError):
        ShopifyOrderDTO()  # type: ignore[call-arg]
