import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.models.analytics_alert import AnalyticsAlert, AnalyticsAlertRule
from app.repositories.base import BaseRepository


class AnalyticsAlertRuleRepository(BaseRepository[AnalyticsAlertRule]):
    model = AnalyticsAlertRule

    def list_enabled(self) -> list[AnalyticsAlertRule]:
        return list(self.db.scalars(select(AnalyticsAlertRule).where(AnalyticsAlertRule.enabled)))

    def list_all(self) -> list[AnalyticsAlertRule]:
        return list(self.db.scalars(select(AnalyticsAlertRule)))


class AnalyticsAlertRepository(BaseRepository[AnalyticsAlert]):
    model = AnalyticsAlert

    def recently_fired(self, rule_id: uuid.UUID, *, cooldown_minutes: int) -> bool:
        cutoff = datetime.now(UTC) - timedelta(minutes=cooldown_minutes)
        stmt = select(func.count()).where(
            AnalyticsAlert.rule_id == rule_id, AnalyticsAlert.created_at >= cutoff
        )
        return (self.db.scalar(stmt) or 0) > 0

    def list_paginated(
        self, *, page: int = 1, page_size: int = 20
    ) -> tuple[list[AnalyticsAlert], int]:
        total = self.db.scalar(select(func.count()).select_from(AnalyticsAlert)) or 0
        stmt = (
            select(AnalyticsAlert)
            .order_by(AnalyticsAlert.created_at.desc())
            .limit(page_size)
            .offset((page - 1) * page_size)
        )
        return list(self.db.scalars(stmt)), total
