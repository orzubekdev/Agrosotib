import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import AdminRoleName, AdminUserStatus
from app.schemas.base import ORMBase


class AdminLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=255)
    # Phase 19 spec §108-109 — omitted on the first attempt; if the account
    # has MFA enabled, login responds MFA_CODE_REQUIRED and the client
    # re-submits this same request with the code filled in.
    mfa_code: str | None = Field(None, min_length=6, max_length=6)


class AdminMfaEnrollResponse(BaseModel):
    secret: str
    otpauth_uri: str


class AdminMfaConfirmRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6)


class AdminMfaDisableRequest(BaseModel):
    code: str = Field(..., min_length=6, max_length=6)


class AdminRefreshRequest(BaseModel):
    refresh_token: str


class AdminLogoutRequest(BaseModel):
    refresh_token: str


class AdminPasswordResetRequest(BaseModel):
    email: EmailStr


class AdminPasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=255)


class AdminUserSummary(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str | None
    role: AdminRoleName
    permissions: list[str] | None


class AdminTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    admin_user: AdminUserSummary


class AdminMeResponse(BaseModel):
    id: uuid.UUID | None
    email: str | None
    full_name: str | None
    role: AdminRoleName | None
    permissions: list[str] | None
    is_legacy: bool


class AdminRoleRead(ORMBase):
    id: uuid.UUID
    name: AdminRoleName
    description: str | None
    permissions: list[str]


class AdminUserCreate(BaseModel):
    """Spec §4 — admin creation is a SUPER_ADMIN-only, audited operation."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=255)
    phone: str = Field(..., min_length=5, max_length=20)
    admin_role_id: uuid.UUID


class AdminUserRead(ORMBase):
    id: uuid.UUID
    email: str
    admin_role_id: uuid.UUID
    status: AdminUserStatus
    last_login_at: datetime | None
    created_at: datetime
