"""Admin panel authentication + admin-account management (Phase 11 spec §1,
§4). Separate login flow from the marketplace's phone+OTP `/auth/*` —
email+password, its own token type. See `core/dependencies.py::
get_current_admin_principal` for how this and the legacy `User(role=ADMIN)`
path both converge on the pre-existing `/admin/*` surface.
"""

import redis
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    AdminPrincipal,
    get_current_admin_principal,
    require_admin_principal,
)
from app.core.exceptions import AdminAuthError, AdminRoleNotFoundError, DuplicateAdminEmailError
from app.core.passwords import hash_password, validate_password_strength
from app.core.redis import get_redis
from app.core.request_utils import client_ip
from app.models.admin_rbac import AdminUser
from app.models.enums import UserRole
from app.models.user import User
from app.repositories.admin_rbac_repository import AdminRoleRepository, AdminUserRepository
from app.repositories.user_repository import UserRepository
from app.schemas.admin_auth import (
    AdminLoginRequest,
    AdminLogoutRequest,
    AdminMeResponse,
    AdminMfaConfirmRequest,
    AdminMfaDisableRequest,
    AdminMfaEnrollResponse,
    AdminPasswordResetConfirm,
    AdminPasswordResetRequest,
    AdminRefreshRequest,
    AdminRoleRead,
    AdminTokenResponse,
    AdminUserCreate,
    AdminUserRead,
    AdminUserSummary,
)
from app.schemas.base import MessageResponse
from app.schemas.pagination import Page
from app.services.admin_auth_service import AdminAuthService, AdminTokenPair
from app.services.admin_mfa_service import AdminMfaService
from app.services.audit_service import AuditService

router = APIRouter(prefix="/admin/auth", tags=["admin-auth"])
admin_users_router = APIRouter(prefix="/admin", tags=["admin"])

_require_manage_admins = require_admin_principal("admin_users.manage")


def get_admin_auth_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> AdminAuthService:
    return AdminAuthService(db, redis_client)


def _to_token_response(pair: AdminTokenPair, admin_user: AdminUser) -> AdminTokenResponse:
    return AdminTokenResponse(
        access_token=pair.access_token,
        refresh_token=pair.refresh_token,
        expires_in=pair.expires_in,
        admin_user=AdminUserSummary(
            id=admin_user.id,
            email=admin_user.email,
            full_name=admin_user.user.full_name,
            role=admin_user.admin_role.name,
            permissions=None,
        ),
    )


@router.post(
    "/login",
    response_model=AdminTokenResponse,
    summary="Admin login (email + password)",
    responses={
        400: {"description": "INVALID_MFA_CODE"},
        401: {"description": "ADMIN_AUTH_ERROR or MFA_CODE_REQUIRED"},
        403: {"description": "ADMIN_ACCOUNT_BLOCKED"},
        429: {"description": "ADMIN_LOGIN_RATE_LIMIT or ADMIN_ACCOUNT_LOCKED"},
    },
)
def login(
    payload: AdminLoginRequest,
    request: Request,
    auth: AdminAuthService = Depends(get_admin_auth_service),
) -> AdminTokenResponse:
    pair, admin_user = auth.login(
        payload.email,
        payload.password,
        ip=client_ip(request),
        device_info=request.headers.get("user-agent"),
        mfa_code=payload.mfa_code,
    )
    return _to_token_response(pair, admin_user)


@router.post(
    "/refresh",
    response_model=AdminTokenResponse,
    summary="Rotate an admin refresh token",
    responses={401: {"description": "INVALID_REFRESH_TOKEN or TOKEN_EXPIRED"}},
)
def refresh(
    payload: AdminRefreshRequest,
    request: Request,
    auth: AdminAuthService = Depends(get_admin_auth_service),
) -> AdminTokenResponse:
    pair, admin_user = auth.refresh(
        payload.refresh_token, ip=client_ip(request), device_info=request.headers.get("user-agent")
    )
    return _to_token_response(pair, admin_user)


@router.post("/logout", response_model=MessageResponse, summary="Revoke one admin session")
def logout(
    payload: AdminLogoutRequest, auth: AdminAuthService = Depends(get_admin_auth_service)
) -> MessageResponse:
    auth.logout(payload.refresh_token)
    return MessageResponse(message="Logged out")


@router.post(
    "/logout-all", response_model=MessageResponse, summary="Revoke every session for this admin"
)
def logout_all(
    principal: AdminPrincipal = Depends(get_current_admin_principal),
    auth: AdminAuthService = Depends(get_admin_auth_service),
) -> MessageResponse:
    if principal.admin_user is not None:
        auth.logout_all(principal.admin_user.id)
    return MessageResponse(message="All sessions revoked")


@router.post(
    "/password/reset-request",
    response_model=MessageResponse,
    summary="Request a password reset email (spec §74)",
    responses={429: {"description": "PASSWORD_RESET_RATE_LIMIT"}},
)
def request_password_reset(
    payload: AdminPasswordResetRequest,
    request: Request,
    auth: AdminAuthService = Depends(get_admin_auth_service),
) -> MessageResponse:
    auth.request_password_reset(payload.email, client_ip(request))
    return MessageResponse(message="If that email exists, a reset link has been sent")


@router.post(
    "/password/reset-confirm",
    response_model=MessageResponse,
    summary="Confirm a password reset with the emailed token",
    responses={400: {"description": "INVALID_EMAIL_TOKEN or EMAIL_TOKEN_EXPIRED"}},
)
def confirm_password_reset(
    payload: AdminPasswordResetConfirm, auth: AdminAuthService = Depends(get_admin_auth_service)
) -> MessageResponse:
    auth.reset_password(payload.token, payload.new_password)
    return MessageResponse(message="Password reset — please log in again")


@router.get("/me", response_model=AdminMeResponse, summary="Current admin identity")
def me(principal: AdminPrincipal = Depends(get_current_admin_principal)) -> AdminMeResponse:
    if principal.admin_user is None:
        return AdminMeResponse(
            id=None,
            email=None,
            full_name=principal.user.full_name,
            role=None,
            permissions=None,
            is_legacy=True,
        )
    return AdminMeResponse(
        id=principal.admin_user.id,
        email=principal.admin_user.email,
        full_name=principal.user.full_name,
        role=principal.admin_user.admin_role.name,
        permissions=sorted(principal.permissions or []),
        is_legacy=False,
    )


def _require_real_admin_user(principal: AdminPrincipal) -> AdminUser:
    """MFA lives on the `AdminUser` row — the legacy `User(role=ADMIN)`
    login path (spec §1's backward-compat seam) has no such row to attach
    a secret to."""
    if principal.admin_user is None:
        raise AdminAuthError("MFA is only available for real admin accounts, not legacy logins")
    return principal.admin_user


@router.post(
    "/mfa/enroll",
    response_model=AdminMfaEnrollResponse,
    summary="Start MFA enrollment — scan otpauth_uri, then call /mfa/confirm",
    responses={409: {"description": "MFA_ALREADY_ENABLED"}},
)
def mfa_enroll(
    principal: AdminPrincipal = Depends(get_current_admin_principal),
    db: Session = Depends(get_db),
) -> AdminMfaEnrollResponse:
    admin_user = _require_real_admin_user(principal)
    secret, uri = AdminMfaService(db).enroll(admin_user)
    return AdminMfaEnrollResponse(secret=secret, otpauth_uri=uri)


@router.post(
    "/mfa/confirm",
    response_model=MessageResponse,
    summary="Confirm MFA enrollment with a code from the authenticator app",
    responses={
        400: {"description": "INVALID_MFA_CODE"},
        409: {"description": "MFA_ALREADY_ENABLED or MFA_NOT_PENDING"},
    },
)
def mfa_confirm(
    payload: AdminMfaConfirmRequest,
    principal: AdminPrincipal = Depends(get_current_admin_principal),
    db: Session = Depends(get_db),
) -> MessageResponse:
    admin_user = _require_real_admin_user(principal)
    AdminMfaService(db).confirm(admin_user, payload.code)
    return MessageResponse(message="MFA enabled")


@router.post(
    "/mfa/disable",
    response_model=MessageResponse,
    summary="Disable MFA",
    responses={
        400: {"description": "INVALID_MFA_CODE"},
        409: {"description": "MFA_NOT_ENABLED"},
    },
)
def mfa_disable(
    payload: AdminMfaDisableRequest,
    principal: AdminPrincipal = Depends(get_current_admin_principal),
    db: Session = Depends(get_db),
) -> MessageResponse:
    admin_user = _require_real_admin_user(principal)
    AdminMfaService(db).disable(admin_user, payload.code)
    return MessageResponse(message="MFA disabled")


@admin_users_router.get(
    "/roles", response_model=list[AdminRoleRead], summary="List admin roles and their permissions"
)
def list_roles(
    db: Session = Depends(get_db),
    _principal: AdminPrincipal = Depends(get_current_admin_principal),
) -> list[AdminRoleRead]:
    roles = AdminRoleRepository(db)
    return [
        AdminRoleRead(
            id=role.id,
            name=role.name,
            description=role.description,
            permissions=sorted(roles.permission_codes(role.id)),
        )
        for role in roles.list_all()
    ]


@admin_users_router.post(
    "/admin-users",
    response_model=AdminUserRead,
    status_code=201,
    summary="Create a new admin account (spec §4 — audited, admin_users.manage only)",
    responses={
        404: {"description": "ADMIN_ROLE_NOT_FOUND"},
        409: {"description": "DUPLICATE_ADMIN_EMAIL"},
    },
)
def create_admin_user(
    payload: AdminUserCreate,
    request: Request,
    principal: AdminPrincipal = Depends(_require_manage_admins),
    db: Session = Depends(get_db),
) -> AdminUserRead:
    admin_users = AdminUserRepository(db)
    roles = AdminRoleRepository(db)
    users = UserRepository(db)

    validate_password_strength(payload.password)
    if admin_users.get_by_email(payload.email) is not None:
        raise DuplicateAdminEmailError(f"{payload.email} is already an admin account")
    role = roles.get(payload.admin_role_id)
    if role is None:
        raise AdminRoleNotFoundError("Admin role not found")

    linked_user = User(phone=payload.phone, full_name=payload.full_name, role=UserRole.ADMIN)
    users.create(linked_user)

    admin_user = AdminUser(
        user_id=linked_user.id,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        admin_role_id=payload.admin_role_id,
    )
    admin_users.create(admin_user)
    db.commit()

    AuditService(db).log(
        principal,
        action="ADMIN_USER_CREATED",
        entity_type="admin_user",
        entity_id=admin_user.id,
        new_value={"email": admin_user.email, "admin_role_id": str(payload.admin_role_id)},
        ip_address=client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return AdminUserRead.model_validate(admin_user)


@admin_users_router.get(
    "/admin-users", response_model=Page[AdminUserRead], summary="List admin accounts"
)
def list_admin_users(
    page: int = 1,
    page_size: int = 20,
    _principal: AdminPrincipal = Depends(_require_manage_admins),
    db: Session = Depends(get_db),
) -> Page[AdminUserRead]:
    items, total = AdminUserRepository(db).list_paginated(page=page, page_size=page_size)
    return Page.of(
        [AdminUserRead.model_validate(a) for a in items],
        page=page,
        page_size=page_size,
        total=total,
    )
