import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.enums import SupportTicketPriority, SupportTicketStatus
from app.models.support_ticket import SupportTicket
from app.repositories.base import BaseRepository

_DETAIL_OPTIONS = (
    joinedload(SupportTicket.user),
    joinedload(SupportTicket.assigned_admin),
)


class SupportTicketRepository(BaseRepository[SupportTicket]):
    model = SupportTicket

    def get_with_detail(self, ticket_id: uuid.UUID) -> SupportTicket | None:
        stmt = select(SupportTicket).where(SupportTicket.id == ticket_id).options(*_DETAIL_OPTIONS)
        return self.db.scalars(stmt).first()

    def get_owned(self, ticket_id: uuid.UUID, user_id: uuid.UUID) -> SupportTicket | None:
        stmt = (
            select(SupportTicket)
            .where(SupportTicket.id == ticket_id, SupportTicket.user_id == user_id)
            .options(*_DETAIL_OPTIONS)
        )
        return self.db.scalars(stmt).first()

    def list_for_user_paginated(
        self, user_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[SupportTicket], int]:
        base = select(SupportTicket).where(SupportTicket.user_id == user_id)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(SupportTicket.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def list_admin_paginated(
        self,
        *,
        status: SupportTicketStatus | None = None,
        priority: SupportTicketPriority | None = None,
        assigned_admin_id: uuid.UUID | None = None,
        page: int,
        page_size: int,
    ) -> tuple[list[SupportTicket], int]:
        base = select(SupportTicket).options(
            joinedload(SupportTicket.user), joinedload(SupportTicket.assigned_admin)
        )
        if status is not None:
            base = base.where(SupportTicket.status == status)
        if priority is not None:
            base = base.where(SupportTicket.priority == priority)
        if assigned_admin_id is not None:
            base = base.where(SupportTicket.assigned_admin_id == assigned_admin_id)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        items = list(
            self.db.scalars(
                base.order_by(SupportTicket.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def count_open(self) -> int:
        open_statuses = [SupportTicketStatus.OPEN, SupportTicketStatus.IN_PROGRESS]
        return (
            self.db.scalar(
                select(func.count())
                .select_from(SupportTicket)
                .where(SupportTicket.status.in_(open_statuses))
            )
            or 0
        )

    def list_overdue_unescalated(self, *, now: datetime) -> list[SupportTicket]:
        """Input set for `support_sla_check_job` (Phase 14 spec §48-49) —
        still open, past its `sla_due_at`, not already flagged."""
        open_statuses = [SupportTicketStatus.OPEN, SupportTicketStatus.IN_PROGRESS]
        stmt = select(SupportTicket).where(
            SupportTicket.status.in_(open_statuses),
            SupportTicket.sla_due_at.is_not(None),
            SupportTicket.sla_due_at < now,
            SupportTicket.escalated_at.is_(None),
        )
        return list(self.db.scalars(stmt))
