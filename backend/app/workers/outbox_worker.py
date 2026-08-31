"""Outbox worker (Phase 9 spec §6-9) — claims PENDING `OutboxEvent` rows and
fans each one out to the target user(s)'s *non-in-app* notification
channels (push/SMS/email/telegram, per `NotificationPreference`). In-app rows
for order/driver events already exist by the time this runs (created
synchronously at the point the event was raised, Phase 7/8 behaviour,
unchanged) — this worker's job is the part that's genuinely new and
genuinely async-appropriate: durable, retryable fan-out to channels that (in
a real deployment) mean a network call to a third-party provider.

The one exception is `DELIVERY_DELAY_WARNING` (raised by
`workers/delivery_sla_worker.py`), which has no synchronous notifier — its
in-app row *is* created here, via `InAppNotificationProvider`.

`process_outbox_once(db)` is the pure, directly-testable core (mirrors every
other job in `app/jobs/tasks.py`); the Celery task in `app/jobs/tasks.py`
just wraps it with its own DB session, same pattern as
`offer_expiration_job`/`driver_search_retry_job`.
"""

import logging

from sqlalchemy.orm import Session

from app.models.enums import NotificationType, UserRole
from app.models.outbox_event import OutboxEvent
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.notification_repository import NotificationPreferenceRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_providers import InAppNotificationProvider, enabled_providers
from app.services.outbox_service import OutboxService

logger = logging.getLogger("agrosotib.outbox_worker")

# Generic (non-Uzbek-localized-per-role) copy for provider fan-out — the
# in-app notification text created synchronously elsewhere is the
# user-facing copy of record; this is just enough for a push/SMS/email
# summary line.
_TITLE_BY_EVENT_PREFIX = {
    "ORDER_": "Order update",
    "NEW_DRIVER_OFFER": "New delivery job",
    "OFFER_EXPIRED": "Offer expired",
    "OFFER_CANCELLED": "Offer cancelled",
    "DELIVERY_DELAY_WARNING": "Delivery running late",
    "PAYMENT_": "Payment update",
    "REFUND_": "Refund update",
    "PAYOUT_": "Payout update",
    "WALLET_UPDATED": "Wallet balance updated",
}


def _title_for(event_type: str) -> str:
    for prefix, title in _TITLE_BY_EVENT_PREFIX.items():
        if event_type.startswith(prefix):
            return title
    return "Agrosotib update"


def _resolve_recipients(db: Session, event: OutboxEvent) -> list:
    """Users who should receive this event's non-in-app fan-out. Order
    events go to buyer + farmer (+ assigned driver, if any) — the same
    participant set `EventService._order_participant_user_ids` uses for the
    realtime push, so provider fan-out and WebSocket delivery agree on "who
    cares" about this event."""
    if event.aggregate_type == "order":
        order = OrderRepository(db).get(event.aggregate_id)
        if order is None:
            return []
        users = [order.buyer.user, order.farmer.user]
        if order.delivery_request is not None:
            active = next(
                (a for a in order.delivery_request.assignments if a.cancelled_at is None), None
            )
            if active is not None:
                users.append(active.driver.user)
        return users
    if event.aggregate_type == "driver":
        driver = DriverProfileRepository(db).get(event.aggregate_id)
        return [driver.user] if driver is not None else []
    if event.aggregate_type == "delivery":
        # SLA breach warnings (spec §50-51) are an ops-monitoring signal —
        # every active admin gets one, not the driver/buyer/farmer.
        return UserRepository(db).list_active_by_role(UserRole.ADMIN)
    if event.aggregate_type == "user":
        # Financial events (Phase 10 spec §60) — aggregate_id is already the
        # target user's own id, no lookup needed.
        user = UserRepository(db).get(event.aggregate_id)
        return [user] if user is not None else []
    return []


def _dispatch(db: Session, event: OutboxEvent) -> None:
    recipients = _resolve_recipients(db, event)
    title = _title_for(event.event_type)
    body = f"{event.event_type}: {event.payload}"[:500]
    prefs_repo = NotificationPreferenceRepository(db)

    for user in recipients:
        prefs = prefs_repo.get_or_create(user.id)

        if event.event_type == "DELIVERY_DELAY_WARNING" and prefs.in_app:
            InAppNotificationProvider(db, NotificationType.DELIVERY_DELAY_WARNING).send(
                user=user, title=title, body=body, data=event.payload
            )

        for provider in enabled_providers(db, prefs):
            ok = provider.send(user=user, title=title, body=body, data=event.payload)
            if not ok:
                logger.warning(
                    "notification provider failed: type=%s user=%s event=%s",
                    type(provider).__name__,
                    user.id,
                    event.id,
                )


def process_outbox_once(db: Session, *, batch_size: int | None = None) -> int:
    """Claims and processes one batch. Returns the number of events that
    reached PROCESSED (not counting ones that failed and will retry)."""
    outbox = OutboxService(db)
    claimed = outbox.claim_batch(limit=batch_size)
    processed = 0
    for event in claimed:
        try:
            _dispatch(db, event)
            outbox.mark_processed(event)
            processed += 1
        except (
            Exception
        ) as exc:  # noqa: BLE001 - genuinely any provider/DB error should retry, not crash the worker
            outbox.mark_failed(event, error=str(exc))
        db.commit()
    return processed
