"""Background jobs (Phase 8 spec §50, §59) — each opens its own DB session
since a Celery worker is a separate process from the API server. Wiring is
architecture-ready (`celery -A app.core.celery_app worker --beat`) but no
worker runs as part of this project's own verification — same honesty note
as every other Redis/Postgres-dependent piece of this backend without a live
instance to test against.
"""

import uuid
from datetime import UTC, datetime, timedelta

from app.core.celery_app import celery_app
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.job_tracking import track_job
from app.core.redis import redis_client
from app.models.enums import DeliveryRequestStatus, DriverOfferStatus
from app.repositories.delivery_repository import DeliveryRequestRepository, DriverOfferRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.services.analytics_alert_service import AnalyticsAlertService
from app.services.announcement_service import AnnouncementService
from app.services.driver_matching_service import DriverMatchingService
from app.services.event_service import EventService
from app.services.scheduled_report_service import ScheduledReportService
from app.workers.daily_analytics_worker import run_daily_analytics
from app.workers.daily_entity_metrics_worker import run_daily_entity_metrics
from app.workers.delivery_sla_worker import run_sla_check
from app.workers.escrow_release_worker import run_escrow_release
from app.workers.financial_reconciliation_worker import run_financial_reconciliation
from app.workers.hourly_metrics_worker import run_hourly_metrics
from app.workers.location_cleanup_worker import run_cleanup
from app.workers.notification_worker import send_delivery_reminders
from app.workers.outbox_worker import process_outbox_once
from app.workers.payment_timeout_worker import run_payment_timeout_check
from app.workers.product_import_worker import run_product_bulk_import
from app.workers.report_export_worker import run_report_export
from app.workers.stale_delivery_worker import release_stale_deliveries
from app.workers.stock_reservation_worker import release_expired_reservations
from app.workers.support_sla_worker import check_support_sla
from app.workers.system_health_worker import (
    run_failed_event_monitor,
    run_failed_job_monitor,
    run_system_health_check,
)


@celery_app.task(name="jobs.offer_expiration")
@track_job("jobs.offer_expiration")
def offer_expiration_job() -> None:
    """Sweeps every still-SENT offer past DRIVER_OFFER_TIMEOUT_SECONDS to
    EXPIRED (spec §21), then immediately retries matching for any delivery
    request that's now out of pending offers — same fast-retry the
    driver_offer_service reject() path already does inline, needed here too
    because expiration (unlike reject) has no request in flight to trigger
    it."""
    settings = get_settings()
    if not settings.driver_logistics_enabled:  # Phase 25 — nothing to sweep
        return
    db = SessionLocal()
    try:
        offer_repo = DriverOfferRepository(db)
        cutoff = datetime.now(UTC) - timedelta(seconds=settings.driver_offer_timeout_seconds)
        expired = offer_repo.expire_stale(older_than=cutoff)

        events = EventService(db)
        for offer in expired:
            events.emit_driver_event(
                event_type="OFFER_EXPIRED",
                driver_id=offer.driver_id,
                payload={"offer_id": str(offer.id)},
            )

        driver_repo = DriverProfileRepository(db)
        for driver_id in {o.driver_id for o in expired}:
            driver = driver_repo.get(driver_id)
            if driver is not None:
                accepted, total = offer_repo.acceptance_stats(driver.id)
                driver.acceptance_rate = (accepted / total * 100) if total else 0
        db.commit()

        delivery_repo = DeliveryRequestRepository(db)
        matching = DriverMatchingService(db)
        for delivery_request_id in {o.delivery_request_id for o in expired}:
            remaining = [
                o
                for o in offer_repo.list_by_delivery_request(delivery_request_id)
                if o.status == DriverOfferStatus.SENT
            ]
            if remaining:
                continue
            delivery_request = delivery_repo.get(delivery_request_id)
            if delivery_request is None or delivery_request.status not in (
                DeliveryRequestStatus.SEARCHING,
                DeliveryRequestStatus.OFFER_SENT,
            ):
                continue
            delivery_request.status = DeliveryRequestStatus.SEARCHING
            db.commit()
            matching.find_and_offer(delivery_request)
    finally:
        db.close()


@celery_app.task(name="jobs.driver_search_retry")
@track_job("jobs.driver_search_retry")
def driver_search_retry_job() -> None:
    """Periodic retry for delivery requests still SEARCHING with no offers
    outstanding — spec §49-50's 30s/60s/120s backoff (`DRIVER_SEARCH_RETRY_
    SECONDS`), scheduled via Celery beat/countdown at that cadence.
    `search_attempts` (bumped every round by DriverMatchingService) caps
    retries at DRIVER_SEARCH_MAX_ATTEMPTS."""
    settings = get_settings()
    if not settings.driver_logistics_enabled:  # Phase 25 — nothing to retry
        return
    db = SessionLocal()
    try:
        delivery_repo = DeliveryRequestRepository(db)
        matching = DriverMatchingService(db)
        for delivery_request in delivery_repo.list_searching():
            if delivery_request.search_attempts >= settings.driver_search_max_attempts:
                continue
            matching.find_and_offer(delivery_request)
    finally:
        db.close()


@celery_app.task(name="jobs.location_cleanup")
@track_job("jobs.location_cleanup")
def location_cleanup_job(retention_days: int | None = None) -> None:
    """Prunes both location breadcrumb tables older than
    LOCATION_HISTORY_RETENTION_DAYS (spec §19, docs/database.md §6)."""
    if not get_settings().driver_logistics_enabled:  # Phase 25 — nothing accrues
        return
    db = SessionLocal()
    try:
        run_cleanup(db, redis_client, retention_days=retention_days)
    finally:
        db.close()


@celery_app.task(name="jobs.outbox_processor")
@track_job("jobs.outbox_processor")
def outbox_processor_job() -> int:
    """Claims and processes one batch of PENDING outbox events (spec §7) —
    provider fan-out for push/SMS/email/telegram per user preference. See
    `workers/outbox_worker.py` for why in-app rows aren't (re)created here."""
    db = SessionLocal()
    try:
        return process_outbox_once(db)
    finally:
        db.close()


@celery_app.task(name="jobs.delivery_sla_check")
@track_job("jobs.delivery_sla_check")
def delivery_sla_check_job() -> int:
    """Raises DELIVERY_DELAY_WARNING for any delivery that's overstayed its
    current stage (spec §50-51)."""
    if not get_settings().driver_logistics_enabled:  # Phase 25 — no deliveries to check
        return 0
    db = SessionLocal()
    try:
        return len(run_sla_check(db))
    finally:
        db.close()


@celery_app.task(name="jobs.delivery_reminders")
@track_job("jobs.delivery_reminders")
def delivery_reminders_job() -> int:
    """Nudges drivers whose active delivery has sat in one stage too long
    (spec §24's DELIVERY_REMINDER type)."""
    if not get_settings().driver_logistics_enabled:  # Phase 25 — no active deliveries
        return 0
    db = SessionLocal()
    try:
        return send_delivery_reminders(db)
    finally:
        db.close()


# --- Phase 11: admin panel, RBAC & platform management ----------------------


@celery_app.task(name="jobs.daily_analytics")
@track_job("jobs.daily_analytics")
def daily_analytics_job() -> None:
    """Computes and upserts yesterday's `daily_analytics` row (spec §70)."""
    db = SessionLocal()
    try:
        run_daily_analytics(db)
    finally:
        db.close()


@celery_app.task(name="jobs.report_export")
@track_job("jobs.report_export")
def report_export_job(export_id: str) -> None:
    """Generates the file for one `ReportExport` row (spec §59-60)."""
    db = SessionLocal()
    try:
        run_report_export(db, uuid.UUID(export_id))
    finally:
        db.close()


@celery_app.task(name="jobs.system_health_check")
@track_job("jobs.system_health_check")
def system_health_check_job() -> None:
    """Alerts every ADMIN user if a system component is down (spec §41)."""
    db = SessionLocal()
    try:
        run_system_health_check(db)
    finally:
        db.close()


@celery_app.task(name="jobs.failed_job_monitor")
@track_job("jobs.failed_job_monitor")
def failed_job_monitor_job() -> int:
    """Alerts admins when `background_jobs` has FAILED rows (spec §42)."""
    db = SessionLocal()
    try:
        return run_failed_job_monitor(db)
    finally:
        db.close()


@celery_app.task(name="jobs.failed_event_monitor")
@track_job("jobs.failed_event_monitor")
def failed_event_monitor_job() -> int:
    """Alerts admins when outbox events or payments are FAILED (spec §43)."""
    db = SessionLocal()
    try:
        return run_failed_event_monitor(db)
    finally:
        db.close()


# --- Phase 12: marketplace, search, cart & checkout engine ------------------


@celery_app.task(name="jobs.stock_reservation_release")
@track_job("jobs.stock_reservation_release")
def stock_reservation_release_job() -> int:
    """Releases stock held by a checkout whose payment never completed
    within STOCK_RESERVATION_MINUTES (spec §36-38)."""
    db = SessionLocal()
    try:
        return release_expired_reservations(db)
    finally:
        db.close()


# --- Phase 13: driver marketplace & smart dispatch engine -------------------


@celery_app.task(name="jobs.release_stale_delivery")
@track_job("jobs.release_stale_delivery")
def release_stale_delivery_job() -> int:
    """Marks a permanently-unmatched SEARCHING request FAILED and notifies
    the buyer (spec §67-68, §99)."""
    if not get_settings().driver_logistics_enabled:  # Phase 25 — nothing is ever SEARCHING
        return 0
    db = SessionLocal()
    try:
        return len(release_stale_deliveries(db))
    finally:
        db.close()


# --- Phase 14: communication, chat, notifications & support -----------------


@celery_app.task(name="jobs.support_sla_check")
@track_job("jobs.support_sla_check")
def support_sla_check_job() -> int:
    """Escalates any support ticket past its `sla_due_at` with no reply yet
    (spec §48-49)."""
    db = SessionLocal()
    try:
        return len(check_support_sla(db))
    finally:
        db.close()


@celery_app.task(name="jobs.scheduled_notification")
@track_job("jobs.scheduled_notification")
def scheduled_notification_job() -> int:
    """Fans out every due, not-yet-sent announcement to its target audience
    (spec §66-68) — the actual send, queued rather than inline in the admin
    create-announcement request (spec §63)."""
    db = SessionLocal()
    try:
        return len(AnnouncementService(db).send_due())
    finally:
        db.close()


# --- Phase 15: analytics, BI & business intelligence -------------------------


@celery_app.task(name="jobs.daily_entity_metrics")
@track_job("jobs.daily_entity_metrics")
def daily_entity_metrics_job() -> int:
    """Per-driver/farmer/buyer/product/region daily rollups for the
    previous Tashkent-local day (spec §80)."""
    db = SessionLocal()
    try:
        return run_daily_entity_metrics(db)
    finally:
        db.close()


@celery_app.task(name="jobs.hourly_metrics")
@track_job("jobs.hourly_metrics")
def hourly_metrics_job() -> None:
    """Upserts the just-completed hour's row (spec §79, §81)."""
    db = SessionLocal()
    try:
        run_hourly_metrics(db)
    finally:
        db.close()


@celery_app.task(name="jobs.financial_reconciliation")
@track_job("jobs.financial_reconciliation")
def financial_reconciliation_job() -> None:
    """Diffs order-derived vs. ledger-derived GMV/revenue for the previous
    day, flags a CRITICAL alert on mismatch (spec §52)."""
    db = SessionLocal()
    try:
        run_financial_reconciliation(db)
    finally:
        db.close()


@celery_app.task(name="jobs.analytics_alert_check")
@track_job("jobs.analytics_alert_check")
def analytics_alert_check_job() -> int:
    """Evaluates every enabled alert rule against the rolling-24h window
    (spec §61)."""
    db = SessionLocal()
    try:
        return len(AnalyticsAlertService(db).evaluate_all())
    finally:
        db.close()


@celery_app.task(name="jobs.scheduled_report_check")
@track_job("jobs.scheduled_report_check")
def scheduled_report_check_job() -> int:
    """Generates + enqueues every due scheduled report (spec §71-72)."""
    db = SessionLocal()
    try:
        return len(ScheduledReportService(db).run_due())
    finally:
        db.close()


@celery_app.task(name="jobs.analytics_event_retention")
@track_job("jobs.analytics_event_retention")
def analytics_event_retention_job() -> int:
    """Prunes `analytics_events` older than `analytics_event_retention_
    months` (spec §85) — aggregated daily/hourly metrics tables are never
    pruned, only this raw event log."""
    from app.repositories.analytics_event_repository import AnalyticsEventRepository

    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(days=30 * settings.analytics_event_retention_months)
    db = SessionLocal()
    try:
        count = AnalyticsEventRepository(db).purge_before(cutoff)
        db.commit()
        return count
    finally:
        db.close()


# --- Phase 17: marketplace, product discovery & B2B ordering engine --------


@celery_app.task(name="jobs.product_bulk_import")
@track_job("jobs.product_bulk_import")
def product_bulk_import_job(job_id: str) -> None:
    """Processes one farmer CSV bulk-import job (spec §64) — queued from
    `POST /farmer/products/bulk-import` for large files."""
    db = SessionLocal()
    try:
        run_product_bulk_import(db, uuid.UUID(job_id))
    finally:
        db.close()


# --- Phase 18: payment, wallet, escrow & financial system -------------------


@celery_app.task(name="jobs.escrow_release")
@track_job("jobs.escrow_release")
def escrow_release_job() -> int:
    """Releases every RELEASE_PENDING escrow whose hold window has elapsed
    (spec §89) — a no-op sweep under the default `escrow_release_delay_
    hours=0` (nothing is ever left in RELEASE_PENDING to sweep)."""
    db = SessionLocal()
    try:
        return run_escrow_release(db)
    finally:
        db.close()


@celery_app.task(name="jobs.payment_timeout_check")
@track_job("jobs.payment_timeout_check")
def payment_timeout_check_job() -> int:
    """Fails any payment stuck PROCESSING past `payment_verify_after_
    seconds` with no confirming webhook (spec §66, §133)."""
    db = SessionLocal()
    try:
        return run_payment_timeout_check(db)
    finally:
        db.close()
