"""Cart -> checkout (Phase 7 spec §1-14), tests #1-11, #24-25, #29. DB required."""

from decimal import Decimal

import pytest

from app.core.exceptions import (
    CartEmptyError,
    DeliveryAddressRequiredError,
    PriceChangedError,
    QuantityTooHighError,
)
from app.models.enums import DeliveryMethod, VerificationStatus
from app.schemas.checkout import CheckoutRequest
from app.services.checkout_service import CheckoutService
from tests.factories import (
    make_address,
    make_buyer,
    make_cart_item,
    make_farm,
    make_farmer,
    make_product,
)


def _approved_farmer(db, **kwargs):
    return make_farmer(db, verification_status=VerificationStatus.APPROVED, **kwargs)


def test_empty_cart_checkout_raises(db):
    buyer = make_buyer(db)
    service = CheckoutService(db)
    with pytest.raises(CartEmptyError):
        service.checkout(buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP))


def test_single_farmer_pickup_checkout_creates_one_order(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    farm_address = make_address(db)
    farm = make_farm(db, farmer, address=farm_address)
    product = make_product(
        db, farmer, farm_id=farm.id, price=Decimal("8000"), available_quantity=Decimal("100")
    )
    make_cart_item(db, buyer, product, quantity=Decimal("20"))

    order_group = CheckoutService(db).checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP)
    )

    assert len(order_group.orders) == 1
    order = order_group.orders[0]
    assert order.subtotal == Decimal("160000.00")
    assert order.farmer_id == farmer.id
    assert order_group.subtotal == order.subtotal
    assert order_group.total_amount == order.total_amount


def test_multi_farmer_checkout_splits_into_one_order_per_farmer(db):
    buyer = make_buyer(db)
    farmer_a = _approved_farmer(db)
    farmer_b = _approved_farmer(db)
    address_a = make_address(db)
    address_b = make_address(db)
    farm_a = make_farm(db, farmer_a, address=address_a)
    farm_b = make_farm(db, farmer_b, address=address_b)
    product_a = make_product(db, farmer_a, farm_id=farm_a.id, name="Pomidor")
    product_b = make_product(db, farmer_b, farm_id=farm_b.id, name="Bodring")
    make_cart_item(db, buyer, product_a, quantity=Decimal("20"))
    make_cart_item(db, buyer, product_b, quantity=Decimal("15"))

    order_group = CheckoutService(db).checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP)
    )

    assert len(order_group.orders) == 2
    farmer_ids = {o.farmer_id for o in order_group.orders}
    assert farmer_ids == {farmer_a.id, farmer_b.id}
    # order numbers derive from the group number with a letter suffix
    assert {o.order_number for o in order_group.orders} == {
        f"{order_group.group_number}-A",
        f"{order_group.group_number}-B",
    }


def test_order_item_snapshot_matches_product_at_checkout_time(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, name="Pomidor", price=Decimal("8000"))
    make_cart_item(db, buyer, product, quantity=Decimal("20"))

    order_group = CheckoutService(db).checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP)
    )
    order = order_group.orders[0]

    # Farmer changes the product afterwards — the order item must not change.
    product.name = "Pomidor (yangi)"
    product.price = Decimal("9500")
    db.flush()
    db.refresh(order)

    item = order.items[0]
    assert item.product_name_snapshot == "Pomidor"
    assert item.unit_price == Decimal("8000.00")


def test_price_changed_since_cart_add_blocks_checkout(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, price=Decimal("8000"))
    make_cart_item(db, buyer, product, quantity=Decimal("20"), price_snapshot=Decimal("7000"))

    with pytest.raises(PriceChangedError):
        CheckoutService(db).checkout(buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP))


def test_quantity_exceeding_stock_blocks_checkout(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, available_quantity=Decimal("10"))
    item = make_cart_item(db, buyer, product, quantity=Decimal("5"))
    # Simulate someone else buying most of the stock after the item was added.
    product.available_quantity = Decimal("3")
    db.flush()
    item.quantity = Decimal("5")
    db.flush()

    with pytest.raises(QuantityTooHighError):
        CheckoutService(db).checkout(buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP))


def test_successful_checkout_decrements_stock_and_clears_cart(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, available_quantity=Decimal("100"))
    make_cart_item(db, buyer, product, quantity=Decimal("30"))

    CheckoutService(db).checkout(buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP))

    db.refresh(product)
    assert product.available_quantity == Decimal("70.00")

    from app.repositories.cart_repository import CartItemRepository, CartRepository

    cart = CartRepository(db).get_by_buyer(buyer.id)
    assert CartItemRepository(db).list_by_cart(cart.id) == []


def test_stock_fully_consumed_flips_product_out_of_stock(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, available_quantity=Decimal("20"))
    make_cart_item(db, buyer, product, quantity=Decimal("20"))

    CheckoutService(db).checkout(buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP))

    db.refresh(product)
    assert product.available_quantity == Decimal("0.00")
    assert product.status.name == "OUT_OF_STOCK"


# Phase 25: AGROSOTIB_DRIVER checkout is gated off by default
# (DRIVER_LOGISTICS_ENABLED=false) ahead of the address-requirement check
# these two tests exercise, so both need the flag on.
@pytest.mark.usefixtures("driver_logistics_enabled")
def test_driver_delivery_without_address_is_rejected(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id)
    make_cart_item(db, buyer, product, quantity=Decimal("20"))

    with pytest.raises(DeliveryAddressRequiredError):
        CheckoutService(db).checkout(
            buyer, CheckoutRequest(delivery_method=DeliveryMethod.AGROSOTIB_DRIVER)
        )


@pytest.mark.usefixtures("driver_logistics_enabled")
def test_driver_delivery_creates_delivery_request(db):
    from app.models.delivery import DeliveryRequest

    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    farm_address = make_address(db, lat=41.31, lng=69.24)
    buyer_address = make_address(db, buyer.user, lat=41.35, lng=69.30)
    farm = make_farm(db, farmer, address=farm_address)
    product = make_product(db, farmer, farm_id=farm.id)
    make_cart_item(db, buyer, product, quantity=Decimal("20"))

    order_group = CheckoutService(db).checkout(
        buyer,
        CheckoutRequest(
            address_id=buyer_address.id, delivery_method=DeliveryMethod.AGROSOTIB_DRIVER
        ),
    )
    order = order_group.orders[0]

    delivery_request = db.query(DeliveryRequest).filter(DeliveryRequest.order_id == order.id).one()
    assert delivery_request.status.name == "SEARCHING"
    assert delivery_request.distance_km is not None
    assert order.delivery_fee > 0


def test_idempotency_key_returns_the_same_group_on_retry(db):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(db, farmer, farm_id=farm.id, available_quantity=Decimal("100"))
    make_cart_item(db, buyer, product, quantity=Decimal("20"))

    service = CheckoutService(db)
    first = service.checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP), idempotency_key="abc123"
    )

    # A retried request (cart is already empty now) must return the same
    # group instead of raising CART_EMPTY.
    second = service.checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP), idempotency_key="abc123"
    )

    assert first.id == second.id
    db.refresh(product)
    assert product.available_quantity == Decimal("80.00")  # decremented only once
