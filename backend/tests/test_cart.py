"""Buyer cart — creation, add/update/remove, quantity/minimum-order
validation, multi-farmer support, out-of-stock protection, and price-change
detection — service-level (DB required)."""

import uuid
from decimal import Decimal

import pytest

from app.core.exceptions import (
    CartEmptyError,
    CartItemNotFoundError,
    ForbiddenError,
    ProductInactiveError,
    QuantityTooHighError,
    QuantityTooLowError,
)
from app.models.enums import ProductUnit, VerificationStatus
from app.schemas.cart import CartItemCreate, CartItemUpdate
from app.schemas.product import ProductCreate, ProductUpdate
from app.services.cart_service import CartService
from app.services.product_service import ProductService
from tests.factories import make_buyer, make_category, make_farmer


def _active_farmer(db):
    return make_farmer(db, verification_status=VerificationStatus.APPROVED)


def _make_product(db, farmer, category, **kwargs):
    payload = ProductCreate(
        name=kwargs.pop("name", "Pomidor"),
        category_id=category.id,
        price=kwargs.pop("price", Decimal("8000")),
        unit=kwargs.pop("unit", ProductUnit.KG),
        available_quantity=kwargs.pop("available_quantity", 100),
        minimum_order_quantity=kwargs.pop("minimum_order_quantity", 10),
        **kwargs,
    )
    return ProductService(db).create(farmer, payload)


def test_cart_is_created_lazily(db):
    buyer = make_buyer(db)
    service = CartService(db)

    cart_view = service.get_cart_view(buyer)

    assert cart_view.buyer_id == buyer.id
    assert cart_view.items == []


def test_add_cart_item(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = CartService(db)

    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))
    cart_view = service.get_cart_view(buyer)

    assert len(cart_view.items) == 1
    assert cart_view.items[0].quantity == 20
    assert cart_view.items[0].price_snapshot == 8000.0


def test_adding_same_product_twice_combines_quantity(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category, available_quantity=100)
    service = CartService(db)

    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=15))

    cart_view = service.get_cart_view(buyer)
    assert len(cart_view.items) == 1
    assert cart_view.items[0].quantity == 35


def test_update_cart_item(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = CartService(db)
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))
    item_id = service.get_cart_view(buyer).items[0].id

    service.update_item(buyer, item_id, CartItemUpdate(quantity=40))

    assert service.get_cart_view(buyer).items[0].quantity == 40


def test_remove_cart_item(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = CartService(db)
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))
    item_id = service.get_cart_view(buyer).items[0].id

    service.remove_item(buyer, item_id)

    assert service.get_cart_view(buyer).items == []


def test_cart_item_ownership_protection(db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = CartService(db)
    service.add_item(buyer_a, CartItemCreate(product_id=product.id, quantity=20))
    item_id = service.get_cart_view(buyer_a).items[0].id

    with pytest.raises(ForbiddenError):
        service.update_item(buyer_b, item_id, CartItemUpdate(quantity=5))
    with pytest.raises(ForbiddenError):
        service.remove_item(buyer_b, item_id)


def test_cart_item_not_found(db):
    buyer = make_buyer(db)
    service = CartService(db)

    with pytest.raises(CartItemNotFoundError):
        service.remove_item(buyer, uuid.uuid4())


def test_quantity_below_minimum_order_rejected(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category, minimum_order_quantity=50)
    service = CartService(db)

    with pytest.raises(QuantityTooLowError):
        service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=10))


def test_quantity_above_available_stock_rejected(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category, available_quantity=30)
    service = CartService(db)

    with pytest.raises(QuantityTooHighError):
        service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=50))


def test_out_of_stock_product_cannot_be_added(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    ProductService(db).update(farmer, product.id, ProductUpdate(available_quantity=0))
    service = CartService(db)

    with pytest.raises(ProductInactiveError):
        service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=5))


def test_multi_farmer_cart(db):
    buyer = make_buyer(db)
    farmer_a = _active_farmer(db)
    farmer_b = _active_farmer(db)
    farmer_c = _active_farmer(db)
    category = make_category(db)
    product_a = _make_product(db, farmer_a, category, name="Pomidor")
    product_b = _make_product(db, farmer_b, category, name="Bodring")
    product_c = _make_product(db, farmer_c, category, name="Piyoz")
    service = CartService(db)

    service.add_item(buyer, CartItemCreate(product_id=product_a.id, quantity=100))
    service.add_item(buyer, CartItemCreate(product_id=product_b.id, quantity=50))
    service.add_item(buyer, CartItemCreate(product_id=product_c.id, quantity=20))

    cart_view = service.get_cart_view(buyer)
    assert len(cart_view.items) == 3
    assert cart_view.farmers_count == 3


def test_price_change_detection(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category, price=Decimal("8000"))
    service = CartService(db)
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))

    assert service.get_cart_view(buyer).items[0].price_changed is False

    product.price = Decimal("9500")
    db.commit()

    item = service.get_cart_view(buyer).items[0]
    assert item.price_changed is True
    assert item.product.current_price == 9500.0
    assert item.price_snapshot == 8000.0


def test_validate_for_checkout_empty_cart(db):
    buyer = make_buyer(db)
    service = CartService(db)

    with pytest.raises(CartEmptyError):
        service.validate_for_checkout(buyer)


def test_validate_for_checkout_detects_price_change(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category, price=Decimal("8000"))
    service = CartService(db)
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))
    product.price = Decimal("12000")
    db.commit()

    result = service.validate_for_checkout(buyer)

    assert result.is_valid is False
    assert any(issue.code == "PRICE_CHANGED" for issue in result.issues)


def test_validate_for_checkout_passes_for_a_healthy_cart(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = CartService(db)
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))

    result = service.validate_for_checkout(buyer)

    assert result.is_valid is True
    assert result.issues == []


def test_clear_cart(db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _make_product(db, farmer, category)
    service = CartService(db)
    service.add_item(buyer, CartItemCreate(product_id=product.id, quantity=20))

    service.clear(buyer)

    assert service.get_cart_view(buyer).items == []
