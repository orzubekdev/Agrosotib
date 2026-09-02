import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models.enums import DeliveryMethod, PaymentStatus, TransactionType
from app.models.order import Order
from app.models.order_group import OrderGroup
from app.models.payment import Payment, Transaction
from app.models.rating import Rating
from tests.factories import make_address, make_buyer, make_farmer

COMMISSION_RATE = Decimal("0.07")  # docs/business-logic.md §6 — default 7%, admin-configurable


def _make_order(db, buyer, farmer, address, subtotal: Decimal) -> Order:
    order_group = OrderGroup(
        buyer_id=buyer.id,
        group_number=f"GRP-{uuid.uuid4().hex[:10].upper()}",
        subtotal=subtotal,
        total_amount=subtotal,
    )
    db.add(order_group)
    db.flush()

    order = Order(
        order_group_id=order_group.id,
        buyer_id=buyer.id,
        farmer_id=farmer.id,
        seller_id=farmer.id,
        pickup_address_id=address.id,
        order_number=f"ORD-{uuid.uuid4().hex[:10].upper()}",
        delivery_method=DeliveryMethod.PICKUP,
        subtotal=subtotal,
        total_amount=subtotal,
    )
    db.add(order)
    db.flush()
    return order


def test_rating_creation(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = _make_order(db, buyer, farmer, address, Decimal("100000"))

    rating = Rating(
        order_id=order.id,
        from_user_id=buyer.user_id,
        to_user_id=farmer.user_id,
        rating=5,
        review="Juda yaxshi mahsulot",
    )
    db.add(rating)
    db.flush()

    assert rating.id is not None
    assert rating.rating == 5


def test_rating_out_of_range_is_rejected(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = _make_order(db, buyer, farmer, address, Decimal("100000"))

    db.add(
        Rating(order_id=order.id, from_user_id=buyer.user_id, to_user_id=farmer.user_id, rating=6)
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_rating_unique_per_order_and_pair(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = _make_order(db, buyer, farmer, address, Decimal("100000"))

    db.add(
        Rating(order_id=order.id, from_user_id=buyer.user_id, to_user_id=farmer.user_id, rating=4)
    )
    db.flush()

    # Same buyer rating the same farmer for the same order a second time must fail.
    db.add(
        Rating(order_id=order.id, from_user_id=buyer.user_id, to_user_id=farmer.user_id, rating=5)
    )
    with pytest.raises(IntegrityError):
        db.flush()


def test_commission_transaction_ledger(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    subtotal = Decimal("1000000")
    order = _make_order(db, buyer, farmer, address, subtotal)

    commission = (subtotal * COMMISSION_RATE).quantize(Decimal("0.01"))
    farmer_payout = subtotal - commission
    assert commission == Decimal("70000.00")
    assert farmer_payout == Decimal("930000.00")

    payment = Payment(
        order_id=order.id,
        buyer_id=buyer.id,
        amount=subtotal,
        status=PaymentStatus.PAID,
    )
    db.add(payment)
    db.flush()

    db.add_all(
        [
            Transaction(
                payment_id=payment.id,
                order_id=order.id,
                user_id=buyer.user_id,
                type=TransactionType.BUYER_PAYMENT,
                amount=subtotal,
                description="Buyer to'lovi",
            ),
            Transaction(
                payment_id=payment.id,
                order_id=order.id,
                user_id=farmer.user_id,
                type=TransactionType.PLATFORM_COMMISSION,
                amount=commission,
                description="Platforma komissiyasi (7%)",
            ),
            Transaction(
                payment_id=payment.id,
                order_id=order.id,
                user_id=farmer.user_id,
                type=TransactionType.FARMER_PAYOUT,
                amount=farmer_payout,
                description="Fermerga to'lov",
            ),
        ]
    )
    db.flush()

    ledger = list(db.scalars(select(Transaction).where(Transaction.order_id == order.id)))
    assert len(ledger) == 3

    commission_row = next(t for t in ledger if t.type == TransactionType.PLATFORM_COMMISSION)
    payout_row = next(t for t in ledger if t.type == TransactionType.FARMER_PAYOUT)
    assert commission_row.amount + payout_row.amount == subtotal
