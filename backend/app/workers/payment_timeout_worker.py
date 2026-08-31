"""`jobs.payment_timeout_check` (Phase 18 spec §66, §133) — a payment that's
been sitting PROCESSING (provider accepted the charge but never confirmed
it, and no `PAYMENT_SUCCESS`/`PAYMENT_FAILED` webhook ever arrived) past
`payment_verify_after_seconds` is treated as failed rather than left to hang
forever — the buyer's cart/order isn't silently stuck. Mirrors the existing
`stale_delivery_worker`/`stock_reservation_worker` "sweep the stuck state"
pattern; no live provider re-query exists to attempt (MockPaymentProvider
has no async confirmation step to poll), so this is a straight timeout.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import NotificationType, PaymentStatus
from app.repositories.payment_repository import PaymentRepository
from app.services.notification_service import NotificationService


def run_payment_timeout_check(db: Session, *, batch_size: int = 200) -> int:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(seconds=settings.payment_verify_after_seconds)
    stale = PaymentRepository(db).list_stale_processing(older_than=cutoff, limit=batch_size)

    notifications = NotificationService(db)
    now = datetime.now(UTC)
    for payment in stale:
        payment.status = PaymentStatus.FAILED
        payment.failed_at = now
        order = payment.order
        notifications.create(
            payment.buyer.user_id,
            NotificationType.PAYMENT_FAILED,
            "To'lov muddati tugadi",
            f"{order.order_number if order else ''} uchun to'lov tasdiqlanmadi va bekor qilindi",
        )

    db.commit()
    return len(stale)
