"""Generic cross-role admin user management (Phase 11 spec §7-9). Per-role
detail/verification lives in admin_farmers.py/admin_drivers.py/
admin_buyers.py — this is the "any user, any role" surface."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import AdminPrincipal, require_admin_principal
from app.core.request_utils import client_ip
from app.models.enums import UserAccountStatus, UserRole
from app.schemas.admin import (
    AdminUserDetailRead,
    AdminUserListFilters,
    AdminUserRead,
    UserStatusUpdate,
)
from app.schemas.pagination import Page
from app.services.admin_service import AdminService
from app.services.audit_service import AuditService

router = APIRouter(prefix="/admin/users", tags=["admin"])

_require_read = require_admin_principal("users.read")
_require_block = require_admin_principal("users.block")


def get_admin_service(db: Session = Depends(get_db)) -> AdminService:
    return AdminService(db)


@router.get("", response_model=Page[AdminUserRead], summary="List users (any role)")
def list_users(
    role: UserRole | None = None,
    status: UserAccountStatus | None = None,
    search: str | None = Query(None, max_length=255),
    created_after: date | None = None,
    created_before: date | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _principal: AdminPrincipal = Depends(_require_read),
    service: AdminService = Depends(get_admin_service),
) -> Page[AdminUserRead]:
    filters = AdminUserListFilters(
        role=role,
        status=status,
        search=search,
        created_after=created_after,
        created_before=created_before,
    )
    items, total = service.list_users(filters, page=page, page_size=page_size)
    return Page.of(
        [AdminUserRead.model_validate(u) for u in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/{user_id}",
    response_model=AdminUserDetailRead,
    summary="User detail — profile, orders/payments/ratings counts",
    responses={404: {"description": "USER_NOT_FOUND"}},
)
def get_user(
    user_id: uuid.UUID,
    _principal: AdminPrincipal = Depends(_require_read),
    service: AdminService = Depends(get_admin_service),
) -> AdminUserDetailRead:
    user = service.get_user(user_id)
    counts = service.user_activity_counts(user)
    return AdminUserDetailRead(
        id=user.id,
        phone=user.phone,
        full_name=user.full_name,
        role=user.role,
        is_active=user.is_active,
        is_verified=user.is_verified,
        status=user.status,
        status_reason=user.status_reason,
        created_at=user.created_at,
        **counts,
    )


@router.patch(
    "/{user_id}/status",
    response_model=AdminUserRead,
    summary="Activate/block/suspend a user (spec §9)",
    responses={404: {"description": "USER_NOT_FOUND"}},
)
def set_user_status(
    user_id: uuid.UUID,
    payload: UserStatusUpdate,
    request: Request,
    principal: AdminPrincipal = Depends(_require_block),
    service: AdminService = Depends(get_admin_service),
    db: Session = Depends(get_db),
) -> AdminUserRead:
    before = service.get_user(user_id)
    old_status = before.status.value
    user = service.set_user_status(user_id, payload)
    AuditService(db).log(
        principal,
        action=f"USER_STATUS_{payload.status.value}",
        entity_type="user",
        entity_id=user.id,
        old_value={"status": old_status},
        new_value={"status": payload.status.value, "reason": payload.reason},
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return AdminUserRead.model_validate(user)
