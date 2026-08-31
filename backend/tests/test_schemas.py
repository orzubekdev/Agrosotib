"""Pydantic schema validation — pure Python, no database required. Run with
just `pip install -r requirements-dev.txt && pytest tests/test_schemas.py`."""

import uuid

import pytest
from pydantic import ValidationError

from app.models.enums import BusinessType, ProductUnit, UserRole
from app.schemas.favorite import FavoriteCreate
from app.schemas.product import ProductCreate
from app.schemas.rating import RatingCreate
from app.schemas.user import UserCreate


def test_user_create_valid():
    user = UserCreate(phone="+998901234567", full_name="Ali", role=UserRole.BUYER)
    assert user.role == UserRole.BUYER


def test_user_create_requires_role():
    with pytest.raises(ValidationError):
        UserCreate(phone="+998901234567", full_name="Ali")


def test_product_price_must_be_positive():
    with pytest.raises(ValidationError):
        ProductCreate(
            category_id=uuid.uuid4(),
            name="Pomidor",
            price=0,
            unit=ProductUnit.KG,
            available_quantity=10,
            minimum_order_quantity=5,
        )


def test_product_create_valid():
    product = ProductCreate(
        category_id=uuid.uuid4(),
        name="Pomidor",
        price=8000,
        unit=ProductUnit.KG,
        available_quantity=1000,
        minimum_order_quantity=50,
    )
    assert product.currency == "UZS"


def test_rating_out_of_range_rejected():
    with pytest.raises(ValidationError):
        RatingCreate(
            order_id=uuid.uuid4(), from_user_id=uuid.uuid4(), to_user_id=uuid.uuid4(), rating=6
        )


def test_favorite_requires_exactly_one_target():
    with pytest.raises(ValidationError):
        FavoriteCreate(buyer_id=uuid.uuid4())

    with pytest.raises(ValidationError):
        FavoriteCreate(buyer_id=uuid.uuid4(), product_id=uuid.uuid4(), farmer_id=uuid.uuid4())

    # Exactly one is fine.
    FavoriteCreate(buyer_id=uuid.uuid4(), product_id=uuid.uuid4())


def test_buyer_business_type_enum():
    from app.schemas.buyer import BuyerProfileUpdate

    profile = BuyerProfileUpdate(company_name="Test", business_type=BusinessType.CAFE)
    assert profile.business_type == BusinessType.CAFE
