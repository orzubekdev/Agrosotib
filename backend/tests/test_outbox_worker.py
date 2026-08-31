"""Outbox worker dispatch — recipient resolution, preference-gated provider
fan-out, in-app creation for SLA warnings (Phase 9 spec §7, §30, test #7
indirectly, test #14 in-app creation path). DB required."""

from app.models.enums import DeliveryRequestStatus, NotificationType, OutboxStatus, UserRole
from app.repositories.notification_repository import NotificationRepository
from app.workers.outbox_worker import process_outbox_once
from tests.factories import (
    make_address,
    make_buyer,
    make_delivery_request,
    make_farmer,
    make_notification_preference,
    make_order,
    make_outbox_event,
    make_user,
)


def test_process_marks_order_event_processed(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    event = make_outbox_event(
        db, event_type="ORDER_CONFIRMED", aggregate_type="order", aggregate_id=order.id
    )

    processed = process_outbox_once(db)

    assert processed == 1
    assert event.status == OutboxStatus.PROCESSED


def test_process_respects_disabled_push_preference(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    make_notification_preference(
        db, buyer.user, push=False, sms=False, email=False, telegram=False, in_app=True
    )
    make_outbox_event(
        db, event_type="ORDER_CONFIRMED", aggregate_type="order", aggregate_id=order.id
    )

    # Should not raise even though every non-in-app channel is disabled —
    # zero providers is a valid (empty) fan-out set.
    processed = process_outbox_once(db)
    assert processed == 1


def test_sla_warning_creates_in_app_notification_for_admins(db):
    admin = make_user(db, UserRole.ADMIN)
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    delivery_request = make_delivery_request(db, order, status=DeliveryRequestStatus.ASSIGNED)
    make_outbox_event(
        db,
        event_type="DELIVERY_DELAY_WARNING",
        aggregate_type="delivery",
        aggregate_id=delivery_request.id,
        payload={"delivery_request_id": str(delivery_request.id)},
    )

    process_outbox_once(db)

    notifications = NotificationRepository(db).list_for_user_paginated(admin.id)
    items, total = notifications
    assert total == 1
    assert items[0].type == NotificationType.DELIVERY_DELAY_WARNING


def test_dispatch_failure_marks_event_for_retry(db, monkeypatch):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    make_outbox_event(
        db, event_type="ORDER_CONFIRMED", aggregate_type="order", aggregate_id=order.id
    )

    import app.workers.outbox_worker as worker_module

    def _boom(db, event):
        raise RuntimeError("provider exploded")

    monkeypatch.setattr(worker_module, "_dispatch", _boom)

    processed = process_outbox_once(db)
    assert processed == 0

    from sqlalchemy import select

    from app.models.outbox_event import OutboxEvent

    row = db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id == order.id)).first()
    assert row.attempts == 1
    assert row.status == OutboxStatus.PENDING
    assert "provider exploded" in row.last_error
