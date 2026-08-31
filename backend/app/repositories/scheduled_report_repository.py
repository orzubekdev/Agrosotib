import uuid
from datetime import UTC, datetime

from sqlalchemy import select

from app.models.scheduled_report import ScheduledReport
from app.repositories.base import BaseRepository


class ScheduledReportRepository(BaseRepository[ScheduledReport]):
    model = ScheduledReport

    def list_due(self) -> list[ScheduledReport]:
        now = datetime.now(UTC)
        stmt = select(ScheduledReport).where(
            ScheduledReport.is_active == True,  # noqa: E712
            ScheduledReport.next_run_at <= now,
        )
        return list(self.db.scalars(stmt))

    def list_for_admin(self, admin_id: uuid.UUID) -> list[ScheduledReport]:
        return list(
            self.db.scalars(select(ScheduledReport).where(ScheduledReport.admin_id == admin_id))
        )
