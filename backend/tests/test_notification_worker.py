"""`workers/notification_worker.py` — driver-facing DELIVERY_REMINDER nudges
(Phase 9 spec §24). DB required."""

from datetime import UTC, datetime, timedelta

from app.models.enums import DeliveryRequestStatus, NotificationType
from app.repositories.notification_repository import NotificationRepository
from app.workers.notification_worker import send_delivery_reminders
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
)


def test_send_delivery_reminders_notifies_the_assigned_driver(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    delivery_request.updated_at = datetime.now(UTC) - timedelta(hours=1)
    driver = make_available_driver(db)
    make_driver_assignment(db, delivery_request, driver)
    db.commit()

    reminded = send_delivery_reminders(db)

    assert reminded == 1
    items, total = NotificationRepository(db).list_for_user_paginated(driver.user_id)
    assert total == 1
    assert items[0].type == NotificationType.DELIVERY_REMINDER


def test_send_delivery_reminders_skips_fresh_assignment(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    driver = make_available_driver(db)
    make_driver_assignment(db, delivery_request, driver)
    db.commit()

    reminded = send_delivery_reminders(db)

    assert reminded == 0
