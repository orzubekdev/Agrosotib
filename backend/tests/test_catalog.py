from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.cart import Cart, CartItem
from app.models.enums import ProductStatus, ProductUnit
from tests.factories import make_buyer, make_category, make_farmer, make_product


def test_product_creation(db):
    farmer = make_farmer(db)
    category = make_category(db, name="Sabzavotlar", slug="vegetables")
    product = make_product(
        db,
        farmer,
        category,
        name="Pomidor",
        slug="pomidor",
        price=Decimal("8000"),
        unit=ProductUnit.KG,
        available_quantity=Decimal("1000"),
        minimum_order_quantity=Decimal("50"),
    )

    assert product.id is not None
    assert product.status == ProductStatus.ACTIVE
    assert product.farmer_id == farmer.id
    assert product.category_id == category.id


def test_product_price_must_be_positive(db):
    farmer = make_farmer(db)
    with pytest.raises(IntegrityError):
        make_product(db, farmer, price=Decimal("0"))
        db.flush()


def test_product_minimum_order_quantity_must_be_positive(db):
    farmer = make_farmer(db)
    with pytest.raises(IntegrityError):
        make_product(db, farmer, minimum_order_quantity=Decimal("0"))
        db.flush()


def test_cart_and_cart_items(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer, price=Decimal("8000"))

    cart = Cart(buyer_id=buyer.id)
    db.add(cart)
    db.flush()

    item = CartItem(
        cart_id=cart.id,
        product_id=product.id,
        quantity=Decimal("5"),
        price_snapshot=product.price,
    )
    db.add(item)
    db.flush()

    assert cart.items == [item]
    assert item.price_snapshot == Decimal("8000")


def test_cart_is_unique_per_buyer(db):
    buyer = make_buyer(db)
    db.add(Cart(buyer_id=buyer.id))
    db.flush()

    db.add(Cart(buyer_id=buyer.id))
    with pytest.raises(IntegrityError):
        db.flush()


def test_cart_item_quantity_must_be_positive(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    cart = Cart(buyer_id=buyer.id)
    db.add(cart)
    db.flush()

    db.add(
        CartItem(
            cart_id=cart.id,
            product_id=product.id,
            quantity=Decimal("0"),
            price_snapshot=product.price,
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()
