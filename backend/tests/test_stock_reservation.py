"""Stock reservation lifecycle: RESERVED at checkout, SOLD on payment,
RELEASED on cancel or by the expiry worker (Phase 12 spec §36-38). DB
required."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.models.enums import (
    DeliveryMethod,
    OrderStatus,
    StockReservationStatus,
    VerificationStatus,
)
from app.repositories.stock_reservation_repository import StockReservationRepository
from app.schemas.checkout import CheckoutRequest
from app.schemas.order import OrderCancelRequest
from app.services.checkout_service import CheckoutService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService
from app.workers.stock_reservation_worker import release_expired_reservations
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


def _checked_out_order(db, *, quantity=Decimal("20"), available_quantity=Decimal("100")):
    buyer = make_buyer(db)
    farmer = _approved_farmer(db)
    address = make_address(db)
    farm = make_farm(db, farmer, address=address)
    product = make_product(
        db, farmer, farm_id=farm.id, price=Decimal("8000"), available_quantity=available_quantity
    )
    make_cart_item(db, buyer, product, quantity=quantity)
    order_group = CheckoutService(db).checkout(
        buyer, CheckoutRequest(delivery_method=DeliveryMethod.PICKUP)
    )
    return order_group.orders[0], product


def test_checkout_creates_a_reserved_stock_row_per_item(db):
    order, product = _checked_out_order(
        db, quantity=Decimal("20"), available_quantity=Decimal("100")
    )

    item = order.items[0]
    reservations = StockReservationRepository(db).list_by_order_item_ids([item.id])

    assert len(reservations) == 1
    assert reservations[0].status == StockReservationStatus.RESERVED
    assert reservations[0].quantity == Decimal("20")
    # The hold decremented availability immediately (spec §13/§36).
    db.refresh(product)
    assert product.available_quantity == Decimal("80.00")


def test_payment_success_marks_reservation_sold(db):
    order, _ = _checked_out_order(db)
    item = order.items[0]

    PaymentService(db).pay(order)

    reservation = StockReservationRepository(db).list_by_order_item_ids([item.id])[0]
    assert reservation.status == StockReservationStatus.SOLD
    assert order.status == OrderStatus.CONFIRMED


def test_cancellation_releases_reservation_without_double_restocking(db):
    order, product = _checked_out_order(
        db, quantity=Decimal("20"), available_quantity=Decimal("100")
    )
    item = order.items[0]

    OrderService(db).cancel_order(
        order.buyer, order.id, OrderCancelRequest(reason="CUSTOMER_CHANGED_MIND")
    )

    reservation = StockReservationRepository(db).list_by_order_item_ids([item.id])[0]
    assert reservation.status == StockReservationStatus.RELEASED
    db.refresh(product)
    # Restocked exactly once — back to the pre-checkout quantity.
    assert product.available_quantity == Decimal("100.00")


def test_expiry_worker_releases_unpaid_reservations(db):
    order, product = _checked_out_order(
        db, quantity=Decimal("20"), available_quantity=Decimal("100")
    )
    item = order.items[0]
    reservation = StockReservationRepository(db).list_by_order_item_ids([item.id])[0]

    # Simulate the hold window having passed with no payment.
    reservation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    released = release_expired_reservations(db)

    assert released == 1
    db.refresh(reservation)
    assert reservation.status == StockReservationStatus.RELEASED
    db.refresh(product)
    assert product.available_quantity == Decimal("100.00")
    # The order itself is untouched by the release (spec §43).
    db.refresh(order)
    assert order.status == OrderStatus.PENDING


def test_expiry_worker_ignores_reservations_already_sold(db):
    order, _ = _checked_out_order(db)
    item = order.items[0]
    PaymentService(db).pay(order)

    reservation = StockReservationRepository(db).list_by_order_item_ids([item.id])[0]
    reservation.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    released = release_expired_reservations(db)

    assert released == 0
    db.refresh(reservation)
    assert reservation.status == StockReservationStatus.SOLD
