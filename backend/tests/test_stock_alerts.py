""""Notify me" back-in-stock subscriptions (Phase 12 spec §52-53). DB
required."""

from decimal import Decimal

import pytest

from app.core.exceptions import ProductNotFoundError, StockAlertNotFoundError
from app.models.enums import ProductStatus, VerificationStatus
from app.models.notification import Notification
from app.schemas.product import ProductUpdate
from app.services.product_service import ProductService
from app.services.stock_alert_service import StockAlertService
from tests.factories import make_buyer, make_farmer, make_product


def test_subscribe_is_idempotent(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    service = StockAlertService(db)

    first = service.subscribe(buyer, product.id)
    second = service.subscribe(buyer, product.id)

    assert first.id == second.id
    assert len(service.list_for_buyer(buyer)) == 1


def test_subscribe_unknown_product_raises(db):
    buyer = make_buyer(db)
    with pytest.raises(ProductNotFoundError):
        StockAlertService(db).subscribe(buyer, buyer.id)  # any non-product uuid


def test_unsubscribe_unknown_raises(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    with pytest.raises(StockAlertNotFoundError):
        StockAlertService(db).unsubscribe(buyer, product.id)


def test_restock_notifies_subscribers_and_marks_notified(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    product = make_product(
        db, farmer, available_quantity=Decimal("0"), status=ProductStatus.OUT_OF_STOCK
    )
    StockAlertService(db).subscribe(buyer, product.id)

    ProductService(db).update(farmer, product.id, ProductUpdate(available_quantity=Decimal("50")))

    alert = StockAlertService(db).list_for_buyer(buyer)[0]
    assert alert.notified_at is not None
    notification = (
        db.query(Notification)
        .filter(Notification.user_id == buyer.user_id, Notification.data.isnot(None))
        .order_by(Notification.created_at.desc())
        .first()
    )
    assert notification.data["product_id"] == str(product.id)


def test_going_out_of_stock_resets_notified_at_for_next_restock(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    product = make_product(
        db, farmer, available_quantity=Decimal("0"), status=ProductStatus.OUT_OF_STOCK
    )
    service = ProductService(db)
    StockAlertService(db).subscribe(buyer, product.id)

    service.update(farmer, product.id, ProductUpdate(available_quantity=Decimal("10")))
    service.update(farmer, product.id, ProductUpdate(available_quantity=Decimal("0")))

    alert = StockAlertService(db).list_for_buyer(buyer)[0]
    assert alert.notified_at is None

    service.update(farmer, product.id, ProductUpdate(available_quantity=Decimal("5")))
    alert = StockAlertService(db).list_for_buyer(buyer)[0]
    assert alert.notified_at is not None
