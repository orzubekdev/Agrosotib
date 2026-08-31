"""System/failed-job/failed-event monitoring jobs (Phase 11 spec §41-43,
§74). Each is a thin periodic sweep that notifies every ADMIN-role user
(spec §48's SYSTEM_ALERT/FAILED_PAYMENT/FAILED_EVENT types) when there's
something to look at — no attempt at deduplicating repeat alerts across
runs (spec §79 rules out a full alerting/BI system for this phase)."""

from sqlalchemy.orm import Session

from app.core.redis import redis_client
from app.models.enums import NotificationType, PaymentStatus, UserRole
from app.repositories.background_job_repository import BackgroundJobRepository
from app.repositories.outbox_repository import OutboxEventRepository
from app.repositories.payment_repository import PaymentRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService
from app.services.system_health_service import SystemHealthService


def _notify_admins(db: Session, title: str, body: str) -> None:
    notifications = NotificationService(db)
    for admin in UserRepository(db).list_active_by_role(UserRole.ADMIN):
        notifications.create(admin.id, NotificationType.SYSTEM_ALERT, title, body)


def run_system_health_check(db: Session) -> None:
    health = SystemHealthService(db, redis_client).health()
    down = [c.name for c in health.components if c.status == "down"]
    if down:
        body = f"Quyidagi komponentlar ishlamayapti: {', '.join(down)}"
        _notify_admins(db, "Tizim ogohlantirishi", body)


def run_failed_job_monitor(db: Session) -> int:
    count = BackgroundJobRepository(db).count_failed()
    if count > 0:
        body = f"{count} ta fon vazifa muvaffaqiyatsiz tugadi"
        _notify_admins(db, "Muvaffaqiyatsiz fon vazifalar", body)
    return count


def run_failed_event_monitor(db: Session) -> int:
    outbox_count = OutboxEventRepository(db).count_failed()
    failed_payments = PaymentRepository(db).list_paginated(
        status=PaymentStatus.FAILED, page=1, page_size=1
    )[1]
    total = outbox_count + failed_payments
    if outbox_count > 0:
        _notify_admins(db, "Yetkazilmagan hodisalar", f"{outbox_count} ta hodisa yetkazib bo'lmadi")
    if failed_payments > 0:
        _notify_admins(
            db,
            "Muvaffaqiyatsiz to'lovlar",
            f"{failed_payments} ta to'lov muvaffaqiyatsiz bo'ldi",
        )
    return total
