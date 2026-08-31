"""Admin-configured recurring reports (spec §71-72) — the same idempotent-
sweep pattern `AnnouncementService.send_due()` established in Phase 14: a
Celery beat job (`jobs.scheduled_report_check`) polls for due rows
(`next_run_at <= now()`), triggers generation, then advances `next_run_at`
by the configured frequency so the same schedule is never double-fired on a
re-run."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.exceptions import ScheduledReportNotFoundError
from app.models.enums import ExportFormat, ReportFrequency
from app.models.report_export import ReportExport
from app.models.scheduled_report import ScheduledReport
from app.repositories.report_export_repository import ReportExportRepository
from app.repositories.scheduled_report_repository import ScheduledReportRepository


def _advance(current: datetime, frequency: ReportFrequency) -> datetime:
    if frequency == ReportFrequency.DAILY:
        return current + timedelta(days=1)
    if frequency == ReportFrequency.WEEKLY:
        return current + timedelta(weeks=1)
    return current + timedelta(days=30)  # MONTHLY — a fixed 30-day cadence, not calendar-exact


class ScheduledReportService:
    def __init__(self, db: Session):
        self.db = db
        self.schedules = ScheduledReportRepository(db)
        self.exports = ReportExportRepository(db)

    def create(
        self,
        admin_id: uuid.UUID,
        *,
        report_type: str,
        format: ExportFormat,
        frequency: ReportFrequency,
        filters: dict | None,
        deliver_email: bool,
    ) -> ScheduledReport:
        now = datetime.now(UTC)
        schedule = ScheduledReport(
            admin_id=admin_id,
            report_type=report_type,
            format=format,
            frequency=frequency,
            filters=filters,
            deliver_email=deliver_email,
            next_run_at=_advance(now, frequency),
        )
        self.schedules.create(schedule)
        self.db.commit()
        return schedule

    def list_for_admin(self, admin_id: uuid.UUID) -> list[ScheduledReport]:
        return self.schedules.list_for_admin(admin_id)

    def deactivate(self, admin_id: uuid.UUID, schedule_id: uuid.UUID) -> ScheduledReport:
        schedule = self.schedules.get(schedule_id)
        if schedule is None or schedule.admin_id != admin_id:
            raise ScheduledReportNotFoundError("Scheduled report not found")
        schedule.is_active = False
        self.db.commit()
        return schedule

    def run_due(self) -> list[ReportExport]:
        """Called by the Celery beat job — for every due schedule, creates a
        `ReportExport` row (the same one `POST /admin/reports/export`
        creates) and enqueues `jobs.report_export` for it, exactly as if the
        admin had requested it by hand. Delivery (spec §72) is either the
        admin dashboard export list (always) or, if `deliver_email` is set,
        the existing mock EmailProvider (Phase 14) — triggered by the export
        job once it completes, not here."""
        from app.jobs.tasks import report_export_job

        created: list[ReportExport] = []
        now = datetime.now(UTC)
        for schedule in self.schedules.list_due():
            export = ReportExport(
                admin_id=None,
                performed_by_user_id=schedule.admin_id,
                report_type=schedule.report_type,
                format=schedule.format,
                filters=schedule.filters or {},
            )
            self.db.add(export)
            self.db.flush()
            created.append(export)
            report_export_job.delay(str(export.id))

            schedule.last_run_at = now
            schedule.next_run_at = _advance(now, schedule.frequency)

        self.db.commit()
        return created
