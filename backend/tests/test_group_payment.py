"""Pay every unpaid order in an OrderGroup in one action (Phase 12 spec §22,
§68). DB required."""

from decimal import Decimal

from app.models.enums import DeliveryMethod, PaymentStatus, VerificationStatus
from app.schemas.checkout import CheckoutRequest
from app.services.checkout_service import CheckoutService
from app.services.payment_service import PaymentService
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


def _two_farmer_order_group(db):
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

    return CheckoutService(db).checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP)
    )


def test_pay_group_pays_every_order(db):
    order_group = _two_farmer_order_group(db)

    payments = PaymentService(db).pay_group(order_group.orders)

    assert len(payments) == 2
    assert all(p.status == PaymentStatus.PAID for p in payments)
    assert {p.order_id for p in payments} == {o.id for o in order_group.orders}


def test_pay_group_skips_already_paid_orders(db):
    order_group = _two_farmer_order_group(db)
    already_paid = PaymentService(db).pay(order_group.orders[0])

    payments = PaymentService(db).pay_group(order_group.orders)

    assert len(payments) == 2
    paid_for_first_order = next(p for p in payments if p.order_id == order_group.orders[0].id)
    assert paid_for_first_order.id == already_paid.id


def test_pay_group_idempotency_key_is_scoped_per_order(db):
    order_group = _two_farmer_order_group(db)
    service = PaymentService(db)

    first = service.pay_group(order_group.orders, idempotency_key="buyer-click-1")
    second = service.pay_group(order_group.orders, idempotency_key="buyer-click-1")

    assert {p.id for p in first} == {p.id for p in second}
