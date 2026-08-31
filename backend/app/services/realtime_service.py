"""Admin realtime dashboard aggregation + SLA breach detection (Phase 9 spec
§48-51). The dashboard is polling-based (see `schemas/tracking.py`'s
docstring for why); SLA breach detection is called from
`workers/delivery_sla_worker.py` on a schedule.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.delivery import DeliveryRequest
from app.models.enums import DeliveryRequestStatus, DriverStatus
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.outbox_repository import OutboxEventRepository
from app.schemas.tracking import AdminRealtimeSummaryRead
from app.services.event_service import EventService


def sla_deadline_for(delivery_request: DeliveryRequest, settings) -> timedelta:
    """How long a delivery may sit in its *current* stage before it's
    considered SLA-breached (spec §50-51). Module-level (not a method) so
    `workers/notification_worker.py`'s driver-facing reminder can reuse the
    exact same per-stage thresholds as `RealtimeService`'s admin-facing
    warning, instead of drifting apart."""
    return {
        DeliveryRequestStatus.ASSIGNED: timedelta(
            minutes=settings.sla_driver_assignment_timeout_minutes
        ),
        DeliveryRequestStatus.DRIVER_ARRIVED: timedelta(
            minutes=settings.sla_pickup_timeout_minutes
        ),
        DeliveryRequestStatus.PICKED_UP: timedelta(minutes=settings.sla_delivery_timeout_minutes),
        DeliveryRequestStatus.IN_TRANSIT: timedelta(minutes=settings.sla_delivery_timeout_minutes),
    }.get(delivery_request.status, timedelta(days=365))


class RealtimeService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.delivery_requests = DeliveryRequestRepository(db)
        self.drivers = DriverProfileRepository(db)
        self.orders = OrderRepository(db)
        self.outbox = OutboxEventRepository(db)
        self.events = EventService(db)

    def admin_summary(self) -> AdminRealtimeSummaryRead:
        return AdminRealtimeSummaryRead(
            active_orders=self.orders.count_active(),
            active_deliveries=self.delivery_requests.count_active(),
            drivers_online=self.drivers.count_by_status(DriverStatus.AVAILABLE)
            + self.drivers.count_by_status(DriverStatus.BUSY),
            drivers_busy=self.drivers.count_by_status(DriverStatus.BUSY),
            searching_deliveries=self.delivery_requests.count_by_status(
                DeliveryRequestStatus.SEARCHING
            ),
            failed_events=self.outbox.count_failed(),
        )

    def check_sla_breaches(self) -> list[DeliveryRequest]:
        """Finds every delivery that's overstayed its current stage
        (spec §50-51) and raises exactly one `DELIVERY_DELAY_WARNING` event
        per breach — durable (outbox row) and, once the outbox worker runs,
        visible to admins on their notification channels. Returns the
        breached rows so the caller (the SLA worker, or a test) can assert
        on them without a second query."""
        now = datetime.now(UTC)
        # updated_at moves every time DeliveryService advances the stage, so
        # "how long since updated_at" is exactly "how long in this stage".
        candidates = self.delivery_requests.list_stale_assigned(
            older_than=now - timedelta(minutes=self.settings.sla_driver_assignment_timeout_minutes)
        )
        breached = []
        for delivery_request in candidates:
            deadline = sla_deadline_for(delivery_request, self.settings)
            if now - delivery_request.updated_at < deadline:
                continue
            breached.append(delivery_request)
            self.events.outbox.enqueue(
                event_type="DELIVERY_DELAY_WARNING",
                aggregate_type="delivery",
                aggregate_id=delivery_request.id,
                payload={
                    "delivery_request_id": str(delivery_request.id),
                    "order_id": str(delivery_request.order_id),
                    "status": delivery_request.status.value,
                    "minutes_in_stage": round(
                        (now - delivery_request.updated_at).total_seconds() / 60, 1
                    ),
                },
            )
        self.db.commit()
        return breached
