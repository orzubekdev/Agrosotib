"""release_stale_delivery_job (Phase 13 spec §67-68, §99) — a request still
SEARCHING after exhausting DRIVER_SEARCH_MAX_ATTEMPTS retries, sitting
unresolved past DRIVER_SEARCH_STALE_MINUTES, is marked FAILED and the buyer
is notified. The order itself is left exactly where it is (DRIVER_SEARCHING)
— the buyer then chooses to retry search or cancel (OrderService.
retry_driver_search / cancel_order), same "release stock, don't touch the
order" shape as Phase 12's stock_reservation_worker.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.delivery import DeliveryRequest
from app.models.enums import DeliveryRequestStatus, NotificationType
from app.repositories.delivery_repository import DeliveryRequestRepository
from app.services.notification_service import NotificationService


def release_stale_deliveries(db: Session) -> list[DeliveryRequest]:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(minutes=settings.driver_search_stale_minutes)
    stale = DeliveryRequestRepository(db).list_stale_searching(
        older_than=cutoff, min_attempts=settings.driver_search_max_attempts
    )

    notifications = NotificationService(db)
    for delivery_request in stale:
        delivery_request.status = DeliveryRequestStatus.FAILED
        order = delivery_request.order
        notifications.create(
            order.buyer.user_id,
            NotificationType.NO_DRIVER_AVAILABLE,
            "Hozircha haydovchi topilmadi",
            f"{order.order_number} uchun hozircha mos haydovchi topilmadi. "
            "Qayta urinib ko'ring yoki buyurtmani bekor qiling.",
            data={"order_id": str(order.id)},
        )

    db.commit()
    return stale
