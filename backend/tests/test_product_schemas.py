"""Pydantic-only schema validation for the product/cart module — no DB
required."""

import uuid

import pytest
from pydantic import ValidationError

from app.models.enums import ProductStatus, ProductUnit
from app.schemas.cart import CartItemCreate
from app.schemas.product import ProductCreate, ProductStatusUpdate


def _valid_kwargs(**overrides):
    kwargs = dict(
        name="Pomidor",
        category_id=uuid.uuid4(),
        price=8000,
        unit=ProductUnit.KG,
        available_quantity=100,
        minimum_order_quantity=10,
    )
    kwargs.update(overrides)
    return kwargs


def test_product_create_has_no_farmer_id_field():
    """IDOR guard — the owner always comes from the authenticated farmer
    (mirrors AddressCreate from Phase 5)."""
    assert "farmer_id" not in ProductCreate.model_fields
    assert "slug" not in ProductCreate.model_fields


def test_product_name_is_trimmed():
    product = ProductCreate(**_valid_kwargs(name="  Pomidor  "))
    assert product.name == "Pomidor"


def test_product_name_min_length_enforced():
    with pytest.raises(ValidationError):
        ProductCreate(**_valid_kwargs(name="A"))


def test_product_name_max_length_enforced():
    with pytest.raises(ValidationError):
        ProductCreate(**_valid_kwargs(name="A" * 151))


def test_product_description_max_length_enforced():
    with pytest.raises(ValidationError):
        ProductCreate(**_valid_kwargs(description="x" * 2001))


def test_product_price_must_be_positive():
    with pytest.raises(ValidationError):
        ProductCreate(**_valid_kwargs(price=0))


def test_product_default_currency_is_uzs():
    product = ProductCreate(**_valid_kwargs())
    assert product.currency == "UZS"


def test_product_create_status_rejects_out_of_stock_and_inactive():
    with pytest.raises(ValidationError):
        ProductCreate(**_valid_kwargs(status=ProductStatus.OUT_OF_STOCK))
    with pytest.raises(ValidationError):
        ProductCreate(**_valid_kwargs(status=ProductStatus.INACTIVE))


def test_product_create_status_accepts_draft_and_active():
    assert ProductCreate(**_valid_kwargs(status=ProductStatus.DRAFT)).status == ProductStatus.DRAFT
    assert (
        ProductCreate(**_valid_kwargs(status=ProductStatus.ACTIVE)).status == ProductStatus.ACTIVE
    )


def test_product_status_update_rejects_out_of_stock():
    """OUT_OF_STOCK is derived from available_quantity, not settable by hand."""
    with pytest.raises(ValidationError):
        ProductStatusUpdate(status=ProductStatus.OUT_OF_STOCK)


def test_cart_item_create_requires_positive_quantity():
    with pytest.raises(ValidationError):
        CartItemCreate(product_id=uuid.uuid4(), quantity=0)
