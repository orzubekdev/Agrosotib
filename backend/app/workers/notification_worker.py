"""Proactive driver reminders (Phase 9 spec §24's `DELIVERY_REMINDER` type) —
distinct from `delivery_sla_worker.py`'s admin-facing
`DELIVERY_DELAY_WARNING`: this nudges the *driver themselves* to act
(assigned-but-not-arrived, arrived-but-not-picked-up, ...), reusing the same
per-stage SLA thresholds so the two never disagree about what counts as
"late".
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import NotificationType
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.services.event_service import EventService
from app.services.notification_service import NotificationService
from app.services.realtime_service import sla_deadline_for


def send_delivery_reminders(db: Session) -> int:
    settings = get_settings()
    delivery_requests = DeliveryRequestRepository(db)
    notifications = NotificationService(db)
    events = EventService(db)
    now = datetime.now(UTC)

    # Coarse pre-filter on the smallest per-stage threshold — the precise
    # per-stage deadline check below (sla_deadline_for) is what actually
    # decides whether each candidate is late.
    cutoff = now - timedelta(minutes=settings.sla_driver_assignment_timeout_minutes)
    candidates = delivery_requests.list_stale_assigned(older_than=cutoff)

    reminded = 0
    for delivery_request in candidates:
        if now - delivery_request.updated_at < sla_deadline_for(delivery_request, settings):
            continue
        active = next((a for a in delivery_request.assignments if a.cancelled_at is None), None)
        if active is None:
            continue

        notifications.create(
            active.driver.user_id,
            NotificationType.DELIVERY_REMINDER,
            "Eslatma",
            f"{delivery_request.order.order_number} buyurtmasi bo'yicha harakatni davom ettiring",
            data={"delivery_request_id": str(delivery_request.id)},
        )
        events.emit_driver_event(
            event_type="DELIVERY_REMINDER",
            driver_id=active.driver_id,
            payload={"delivery_request_id": str(delivery_request.id)},
        )
        reminded += 1

    db.commit()
    return reminded
