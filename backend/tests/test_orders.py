import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.delivery import DeliveryRequest, DriverOffer
from app.models.enums import (
    DeliveryMethod,
    DriverOfferStatus,
    OrderStatus,
    ProductUnit,
    RejectionReason,
)
from app.models.order import Order, OrderItem
from app.models.order_group import OrderGroup
from tests.factories import make_address, make_buyer, make_driver, make_farmer, make_product


def _make_order_group(db, buyer, **kwargs) -> OrderGroup:
    group = OrderGroup(
        buyer_id=buyer.id,
        group_number=kwargs.pop("group_number", f"GRP-{uuid.uuid4().hex[:10].upper()}"),
        subtotal=kwargs.pop("subtotal", Decimal("100000")),
        total_amount=kwargs.pop("total_amount", Decimal("100000")),
        **kwargs,
    )
    db.add(group)
    db.flush()
    return group


def _make_order(db, buyer, farmer, pickup_address, **kwargs) -> Order:
    order_group = kwargs.pop("order_group", None) or _make_order_group(db, buyer)
    order = Order(
        order_group_id=order_group.id,
        buyer_id=buyer.id,
        farmer_id=farmer.id,
        seller_id=farmer.id,
        pickup_address_id=pickup_address.id,
        order_number=kwargs.pop("order_number", f"ORD-{uuid.uuid4().hex[:10].upper()}"),
        delivery_method=kwargs.pop("delivery_method", DeliveryMethod.PICKUP),
        subtotal=kwargs.pop("subtotal", Decimal("100000")),
        total_amount=kwargs.pop("total_amount", Decimal("100000")),
        **kwargs,
    )
    db.add(order)
    db.flush()
    return order


def test_order_creation(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)

    order = _make_order(db, buyer, farmer, address)

    assert order.id is not None
    assert order.status == OrderStatus.PENDING
    assert order.delivery_method == DeliveryMethod.PICKUP


def test_order_number_must_be_unique(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)

    _make_order(db, buyer, farmer, address, order_number="ORD-DUPLICATE")
    with pytest.raises(IntegrityError):
        _make_order(db, buyer, farmer, address, order_number="ORD-DUPLICATE")


def test_order_item_snapshot_survives_product_changes(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    product = make_product(db, farmer, name="Pomidor", price=Decimal("8000"))

    order = _make_order(db, buyer, farmer, address)
    item = OrderItem(
        order_id=order.id,
        product_id=product.id,
        product_name_snapshot=product.name,
        unit_price=product.price,
        quantity=Decimal("50"),
        unit=ProductUnit.KG,
        total_price=product.price * Decimal("50"),
    )
    db.add(item)
    db.flush()

    # The farmer edits the product afterwards — the historical order item must
    # not change, per docs/business-logic.md ("eski order buzilmasin").
    product.name = "Pomidor (yangi nav)"
    product.price = Decimal("9500")
    db.flush()
    db.refresh(item)

    assert item.product_name_snapshot == "Pomidor"
    assert item.unit_price == Decimal("8000.00")

    # Deleting the product entirely must not delete order history either —
    # product_id is SET NULL, the snapshot fields remain the source of truth.
    db.delete(product)
    db.flush()
    db.refresh(item)

    assert item.product_id is None
    assert item.product_name_snapshot == "Pomidor"


def test_order_item_quantity_must_be_positive(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    product = make_product(db, farmer)
    order = _make_order(db, buyer, farmer, address)

    db.add(
        OrderItem(
            order_id=order.id,
            product_id=product.id,
            product_name_snapshot=product.name,
            unit_price=product.price,
            quantity=Decimal("0"),
            unit=ProductUnit.KG,
            total_price=Decimal("0"),
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_delivery_request_creation(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db, lat=41.31, lng=69.24)
    order = _make_order(db, buyer, farmer, pickup, delivery_method=DeliveryMethod.AGROSOTIB_DRIVER)

    delivery_request = DeliveryRequest(
        order_id=order.id,
        pickup_location="SRID=4326;POINT(69.24 41.31)",
        destination_location="SRID=4326;POINT(69.30 41.35)",
        cargo_weight_kg=Decimal("500"),
    )
    db.add(delivery_request)
    db.flush()

    assert delivery_request.id is not None
    assert delivery_request.status.name == "SEARCHING"
    assert order.delivery_request.id == delivery_request.id


def test_delivery_request_is_unique_per_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = _make_order(db, buyer, farmer, pickup, delivery_method=DeliveryMethod.AGROSOTIB_DRIVER)

    db.add(
        DeliveryRequest(
            order_id=order.id,
            pickup_location="SRID=4326;POINT(69.24 41.31)",
            destination_location="SRID=4326;POINT(69.30 41.35)",
            cargo_weight_kg=Decimal("500"),
        )
    )
    db.flush()

    db.add(
        DeliveryRequest(
            order_id=order.id,
            pickup_location="SRID=4326;POINT(69.24 41.31)",
            destination_location="SRID=4326;POINT(69.30 41.35)",
            cargo_weight_kg=Decimal("300"),
        )
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_driver_offer_lifecycle(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    driver = make_driver(db)
    order = _make_order(db, buyer, farmer, pickup, delivery_method=DeliveryMethod.AGROSOTIB_DRIVER)
    delivery_request = DeliveryRequest(
        order_id=order.id,
        pickup_location="SRID=4326;POINT(69.24 41.31)",
        destination_location="SRID=4326;POINT(69.30 41.35)",
        cargo_weight_kg=Decimal("500"),
    )
    db.add(delivery_request)
    db.flush()

    offer = DriverOffer(
        delivery_request_id=delivery_request.id,
        driver_id=driver.id,
        offered_price=Decimal("150000"),
        distance_to_pickup_km=Decimal("3.2"),
        sent_at=datetime.now(UTC),
    )
    db.add(offer)
    db.flush()

    assert offer.status == DriverOfferStatus.SENT

    offer.status = DriverOfferStatus.REJECTED
    offer.rejection_reason = RejectionReason.TOO_FAR
    offer.responded_at = datetime.now(UTC)
    db.flush()

    assert offer.status == DriverOfferStatus.REJECTED
    assert offer.rejection_reason == RejectionReason.TOO_FAR
