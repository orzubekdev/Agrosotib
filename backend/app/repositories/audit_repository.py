import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.models.audit_log import AuditLog
from app.repositories.base import BaseRepository


class AuditLogRepository(BaseRepository[AuditLog]):
    """Append-only (spec §46) — deliberately no `update`/`delete` override,
    and callers should never invoke the generic `BaseRepository.update`/
    `delete` on this model either (nothing in this codebase does)."""

    model = AuditLog

    def list_paginated(
        self,
        *,
        admin_id: uuid.UUID | None = None,
        action: str | None = None,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int,
        page_size: int,
    ) -> tuple[list[AuditLog], int]:
        stmt = select(AuditLog).options(
            joinedload(AuditLog.admin), joinedload(AuditLog.performed_by_user)
        )
        if admin_id is not None:
            stmt = stmt.where(AuditLog.admin_id == admin_id)
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)
        if entity_type is not None:
            stmt = stmt.where(AuditLog.entity_type == entity_type)
        if entity_id is not None:
            stmt = stmt.where(AuditLog.entity_id == entity_id)
        if date_from is not None:
            stmt = stmt.where(func.date(AuditLog.created_at) >= date_from)
        if date_to is not None:
            stmt = stmt.where(func.date(AuditLog.created_at) <= date_to)

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(AuditLog.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total
