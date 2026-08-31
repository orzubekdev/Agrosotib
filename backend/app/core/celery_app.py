"""Celery app instance (Phase 8 spec §50, §59). Uses the same Redis instance
already configured for rate limiting/location caching as both broker and
result backend — no new infrastructure dependency. Not run as part of this
project's test suite (no live worker in this sandbox, same as the rest of
the backend's Redis/Postgres-dependent code) — see docs/business-logic.md
for the honest verification status.
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("agrosotib", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_serializer = "json"
celery_app.conf.result_serializer = "json"
celery_app.conf.accept_content = ["json"]
celery_app.conf.timezone = "UTC"

# Beat schedule (spec §50, §59, §6-9) — documented cadence for
# `celery -A app.core.celery_app worker --beat`, not exercised by a live
# worker in this environment (see module docstring). Realtime-sensitive jobs
# (outbox, offer expiration) run every few seconds; housekeeping (SLA sweep,
# reminders, location cleanup) runs on a slower cadence.
celery_app.conf.beat_schedule = {
    "outbox-processor": {"task": "jobs.outbox_processor", "schedule": 5.0},
    "offer-expiration": {"task": "jobs.offer_expiration", "schedule": 10.0},
    "driver-search-retry": {"task": "jobs.driver_search_retry", "schedule": 30.0},
    "delivery-sla-check": {"task": "jobs.delivery_sla_check", "schedule": 120.0},
    "delivery-reminders": {"task": "jobs.delivery_reminders", "schedule": 300.0},
    "location-cleanup": {"task": "jobs.location_cleanup", "schedule": 86400.0},
    # Phase 11 (spec §70, §74) — `jobs.report_export` isn't scheduled here,
    # it's enqueued on demand by the export API endpoint.
    "daily-analytics": {"task": "jobs.daily_analytics", "schedule": 86400.0},
    "system-health-check": {"task": "jobs.system_health_check", "schedule": 300.0},
    "failed-job-monitor": {"task": "jobs.failed_job_monitor", "schedule": 600.0},
    "failed-event-monitor": {"task": "jobs.failed_event_monitor", "schedule": 600.0},
    # Phase 12 (spec §36-38) — stock reservations hold for
    # STOCK_RESERVATION_MINUTES (15 by default), so a sweep every couple of
    # minutes releases them promptly without being wastefully frequent.
    "stock-reservation-release": {
        "task": "jobs.stock_reservation_release",
        "schedule": 120.0,
    },
    # Phase 13 (spec §67-68) — how often to sweep for permanently-unmatched
    # deliveries. Coarser than the 30s driver-search-retry cadence since a
    # request only qualifies once it's already exhausted every retry.
    "release-stale-delivery": {"task": "jobs.release_stale_delivery", "schedule": 300.0},
    # Phase 14 (spec §48-49) — how often to sweep for support tickets that
    # blew past their SLA with no reply yet.
    "support-sla-check": {"task": "jobs.support_sla_check", "schedule": 300.0},
    # Phase 14 (spec §68) — how often to check for due-but-unsent scheduled
    # announcements; matches SCHEDULED_NOTIFICATION_POLL_SECONDS.
    "scheduled-notification": {"task": "jobs.scheduled_notification", "schedule": 60.0},
    # Phase 15 (spec §80-81) — per-entity daily rollups run once a day for
    # the previous Tashkent-local day; hourly metrics every hour.
    "daily-entity-metrics": {"task": "jobs.daily_entity_metrics", "schedule": 86400.0},
    "hourly-metrics": {"task": "jobs.hourly_metrics", "schedule": 3600.0},
    # Phase 15 (spec §52) — daily financial reconciliation, order-derived
    # vs. ledger-derived GMV/revenue for the previous day.
    "financial-reconciliation": {"task": "jobs.financial_reconciliation", "schedule": 86400.0},
    # Phase 15 (spec §61) — how often alert rules are re-evaluated against
    # the rolling-24h window.
    "analytics-alert-check": {"task": "jobs.analytics_alert_check", "schedule": 300.0},
    # Phase 15 (spec §71-72) — how often due scheduled reports are checked.
    "scheduled-report-check": {"task": "jobs.scheduled_report_check", "schedule": 300.0},
    # Phase 15 (spec §85) — raw analytics_events retention sweep.
    "analytics-event-retention": {
        "task": "jobs.analytics_event_retention",
        "schedule": 86400.0,
    },
    # Phase 18 (spec §89) — how often to sweep RELEASE_PENDING escrows past
    # their hold window; a no-op under the default escrow_release_delay_
    # hours=0, but cheap to run frequently once a deployment sets a delay.
    "escrow-release": {"task": "jobs.escrow_release", "schedule": 300.0},
    # Phase 18 (spec §66, §133) — how often to fail payments stuck
    # PROCESSING past payment_verify_after_seconds (default 300s) with no
    # confirming webhook.
    "payment-timeout-check": {"task": "jobs.payment_timeout_check", "schedule": 60.0},
}
