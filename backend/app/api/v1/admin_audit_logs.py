"""Admin audit log viewer (Phase 11 spec §44-46)."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.user import User
from app.schemas.audit import AuditLogRead
from app.schemas.pagination import Page
from app.services.audit_service import AuditService

router = APIRouter(prefix="/admin/audit-logs", tags=["admin"])

_require_read = require_permission("audit_logs.read")


def get_audit_service(db: Session = Depends(get_db)) -> AuditService:
    return AuditService(db)


@router.get("", response_model=Page[AuditLogRead], summary="List audit log entries")
def list_audit_logs(
    admin_id: uuid.UUID | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: AuditService = Depends(get_audit_service),
) -> Page[AuditLogRead]:
    items, total = service.list_paginated(
        admin_id=admin_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [AuditLogRead.model_validate(e) for e in items],
        page=page,
        page_size=page_size,
        total=total,
    )
