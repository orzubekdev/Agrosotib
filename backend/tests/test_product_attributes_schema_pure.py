"""Phase 24 (universal product attributes) — Pydantic-only schema
validation, no DB required. Split out from test_phase24_product_attributes.py
so these run in the fast, DB-free "pure" CI lane (`pytest -k pure`), matching
this project's naming convention for that lane."""

import pytest
from pydantic import ValidationError

from app.models.enums import ProductUnit
from app.schemas.product import ProductCreate, ProductUpdate

SPECS = {"brand": "Samsung", "ram": "8 GB", "storage": "256 GB"}


def test_attributes_defaults_to_none():
    payload = ProductCreate(
        name="Test",
        category_id="11111111-1111-1111-1111-111111111111",
        price=1000,
        unit=ProductUnit.PIECE,
        available_quantity=1,
        minimum_order_quantity=1,
    )
    assert payload.attributes is None


def test_attributes_accepts_a_flat_object():
    payload = ProductCreate(
        name="Test",
        category_id="11111111-1111-1111-1111-111111111111",
        price=1000,
        unit=ProductUnit.PIECE,
        available_quantity=1,
        minimum_order_quantity=1,
        attributes=SPECS,
    )
    assert payload.attributes == SPECS


@pytest.mark.parametrize("bad_value", ["a string", 123, True, ["brand", "Samsung"]])
def test_attributes_rejects_non_object_payloads(bad_value):
    with pytest.raises(ValidationError):
        ProductCreate(
            name="Test",
            category_id="11111111-1111-1111-1111-111111111111",
            price=1000,
            unit=ProductUnit.PIECE,
            available_quantity=1,
            minimum_order_quantity=1,
            attributes=bad_value,
        )


def test_update_schema_also_accepts_attributes():
    payload = ProductUpdate(attributes=SPECS)
    assert payload.attributes == SPECS


def test_update_schema_rejects_a_list_for_attributes():
    with pytest.raises(ValidationError):
        ProductUpdate(attributes=["not", "an", "object"])
