"""Append-only admin audit trail (Phase 11 spec §44-46) — distinct from the
pre-existing `AdminAction` (Phase 4+, left untouched). Routers call
`AuditService.log()` right after a mutating admin action succeeds, passing
whatever `old_value`/`new_value` snapshot makes sense for that action (both
optional — a creation has no old_value, a delete/toggle may not need a
new_value dict beyond the action name itself).
"""

import uuid
from datetime import date

from sqlalchemy.orm import Session

from app.core.dependencies import AdminPrincipal
from app.models.audit_log import AuditLog
from app.repositories.audit_repository import AuditLogRepository


class AuditService:
    def __init__(self, db: Session):
        self.db = db
        self.logs = AuditLogRepository(db)

    def log(
        self,
        principal: AdminPrincipal,
        *,
        action: str,
        entity_type: str,
        entity_id: uuid.UUID | None = None,
        old_value: dict | None = None,
        new_value: dict | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> AuditLog:
        entry = AuditLog(
            admin_id=principal.admin_user.id if principal.admin_user else None,
            performed_by_user_id=principal.user.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_value=old_value,
            new_value=new_value,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.logs.create(entry)
        self.db.commit()
        return entry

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
        return self.logs.list_paginated(
            admin_id=admin_id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
