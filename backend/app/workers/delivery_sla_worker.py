"""Delivery SLA sweep (Phase 9 spec §50-51) — thin wrapper around
`RealtimeService.check_sla_breaches()`, called on a schedule by the Celery
task in `app/jobs/tasks.py`. Kept as its own module (per spec §60's explicit
file list) so it's independently importable/testable the same way every
other worker in this package is, even though the actual breach-detection
logic lives in `RealtimeService` (shared with the admin dashboard's
`failed_events`-adjacent bookkeeping).
"""

from sqlalchemy.orm import Session

from app.models.delivery import DeliveryRequest
from app.services.realtime_service import RealtimeService


def run_sla_check(db: Session) -> list[DeliveryRequest]:
    return RealtimeService(db).check_sla_breaches()
