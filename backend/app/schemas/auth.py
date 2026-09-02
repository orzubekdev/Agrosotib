import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, model_validator

from app.models.enums import BusinessType, Language, UserRole
from app.schemas.base import ORMBase

# Phase 23: FARMER retired from selection — new signups get SELLER. FARMER
# stays defined on UserRole itself only for historical/rollback reasons (see
# docs/PHASE_23_FARMER_TO_SELLER.md).
SELECTABLE_ROLES = (UserRole.SELLER, UserRole.BUYER, UserRole.DRIVER)


def selectable_roles() -> tuple[UserRole, ...]:
    """The roles a new signup may actually pick right now — SELECTABLE_ROLES
    minus DRIVER while DRIVER_LOGISTICS_ENABLED=false (Phase 25). Imported
    lazily to avoid a settings read at module-import time and to stay
    correct if the setting is overridden per-test."""
    from app.core.config import get_settings

    if get_settings().driver_logistics_enabled:
        return SELECTABLE_ROLES
    return tuple(r for r in SELECTABLE_ROLES if r != UserRole.DRIVER)


class SendOtpRequest(BaseModel):
    phone: str = Field(..., examples=["+998901234567"])


class VerifyOtpRequest(BaseModel):
    phone: str = Field(..., examples=["+998901234567"])
    code: str = Field(..., min_length=6, max_length=6, examples=["483921"])


class UserSummary(BaseModel):
    id: uuid.UUID
    phone: str
    role: UserRole | None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserSummary
    is_new_user: bool | None = None


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class LogoutAllResponse(BaseModel):
    success: bool = True
    message: str
    revoked_count: int


class MeResponse(ORMBase):
    id: uuid.UUID
    phone: str
    full_name: str | None
    role: UserRole | None
    is_verified: bool
    is_active: bool
    email: str | None
    is_email_verified: bool
    preferred_language: Language
    created_at: datetime


class SelectRoleRequest(BaseModel):
    role: UserRole
    full_name: str | None = Field(None, max_length=255)

    # SELLER
    business_name: str | None = Field(None, max_length=255)
    # BUYER
    company_name: str | None = Field(None, max_length=255)
    business_type: BusinessType | None = None
    # DRIVER
    license_number: str | None = Field(None, max_length=50)

    @model_validator(mode="after")
    def role_must_be_selectable_and_profile_complete(self) -> "SelectRoleRequest":
        allowed = selectable_roles()
        if self.role not in allowed:
            raise ValueError(f"role must be one of {', '.join(r.value for r in allowed)}")
        if self.role is UserRole.SELLER and not self.business_name:
            raise ValueError("business_name is required for role=SELLER")
        if self.role is UserRole.BUYER and not (self.company_name and self.business_type):
            raise ValueError("company_name and business_type are required for role=BUYER")
        return self


class RolesResponse(BaseModel):
    roles: list[UserRole] = list(SELECTABLE_ROLES)


class SessionRead(ORMBase):
    """One active refresh-token row (Phase 14 spec §76-77) — `token_hash`
    is deliberately never included."""

    id: uuid.UUID
    device_info: str | None
    ip_address: str | None
    created_at: datetime
    expires_at: datetime


class PhoneChangeRequest(BaseModel):
    new_phone: str = Field(..., examples=["+998901234567"])


class PhoneChangeConfirm(BaseModel):
    new_phone: str = Field(..., examples=["+998901234567"])
    code: str = Field(..., min_length=6, max_length=6)


class LanguageUpdate(BaseModel):
    preferred_language: Language


class EmailVerifyRequest(BaseModel):
    email: EmailStr


class EmailVerifyConfirm(BaseModel):
    token: str
