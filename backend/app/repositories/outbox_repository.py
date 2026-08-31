from datetime import UTC, datetime

from sqlalchemy import func, select

from app.models.enums import OutboxStatus
from app.models.outbox_event import OutboxEvent
from app.repositories.base import BaseRepository


class OutboxEventRepository(BaseRepository[OutboxEvent]):
    model = OutboxEvent

    def claim_due(self, *, now: datetime, limit: int) -> list[OutboxEvent]:
        """PENDING rows whose retry backoff has elapsed, oldest first.
        `skip_locked` so a second concurrent worker process doesn't
        double-claim the same rows (Phase 9 spec §7-8)."""
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.status == OutboxStatus.PENDING, OutboxEvent.available_at <= now)
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(self.db.scalars(stmt))

    def count_failed(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(OutboxEvent)
                .where(OutboxEvent.status == OutboxStatus.FAILED)
            )
            or 0
        )

    def count_pending(self) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(OutboxEvent)
                .where(OutboxEvent.status == OutboxStatus.PENDING)
            )
            or 0
        )

    def list_failed_paginated(
        self, *, include_resolved: bool = False, page: int, page_size: int
    ) -> tuple[list[OutboxEvent], int]:
        base = select(OutboxEvent).where(OutboxEvent.status == OutboxStatus.FAILED)
        if not include_resolved:
            base = base.where(OutboxEvent.resolved_at.is_(None))
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(OutboxEvent.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def retry(self, event: OutboxEvent) -> OutboxEvent:
        """Phase 11 spec §43 — admin manual retry: reset to PENDING so the
        outbox worker's own claim query picks it up again immediately."""
        event.status = OutboxStatus.PENDING
        event.attempts = 0
        event.available_at = datetime.now(UTC)
        event.last_error = None
        event.resolved_at = None
        self.db.flush()
        return event

    def resolve(self, event: OutboxEvent) -> OutboxEvent:
        """Acknowledge a dead-lettered event without retrying it."""
        event.resolved_at = datetime.now(UTC)
        self.db.flush()
        return event
