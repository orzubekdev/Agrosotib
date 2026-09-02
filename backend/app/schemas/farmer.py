import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import FarmerStatus, VerificationStatus
from app.schemas.base import ORMBase


class SellerProfileUpdate(BaseModel):
    """Phone is deliberately absent — it belongs to the user's auth identity,
    not the business profile, and is never editable here (Phase 4 spec §3)."""

    business_name: str | None = Field(None, min_length=2, max_length=100)
    description: str | None = Field(None, max_length=1000)

    @field_validator("business_name")
    @classmethod
    def strip_business_name(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("business_name cannot be empty")
        return v


class SellerProfileRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    business_name: str
    description: str | None
    phone: str
    full_name: str | None
    rating: float
    total_sales: float
    verification_status: VerificationStatus
    status: FarmerStatus
    created_at: datetime
    updated_at: datetime


class SellerDashboardResponse(BaseModel):
    total_products: int
    active_products: int
    total_orders: int
    pending_orders: int
    completed_orders: int
    total_sales: float
    current_balance: float
    rating: float
    profile_completion_percentage: int


class PublicSellerProfileRead(BaseModel):
    """Buyer-facing profile — no phone, no exact coordinates, no financials
    (Phase 12 spec §13 adds total_products/total_completed_orders as trust
    signals alongside the existing rating)."""

    id: uuid.UUID
    business_name: str
    description: str | None
    rating: float
    total_sales: float
    total_products: int
    total_completed_orders: int
    verification_status: VerificationStatus
    city: str | None
    district: str | None
    created_at: datetime


# --- Admin -----------------------------------------------------------------


class AdminSellerRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    business_name: str
    description: str | None
    phone: str
    full_name: str | None
    rating: float
    total_sales: float
    verification_status: VerificationStatus
    status: FarmerStatus
    farms_count: int
    created_at: datetime
    updated_at: datetime


class SellerVerificationUpdate(BaseModel):
    status: VerificationStatus
    note: str | None = Field(None, max_length=500)

    @field_validator("status")
    @classmethod
    def status_must_be_decisive(cls, v: VerificationStatus) -> VerificationStatus:
        if v not in (VerificationStatus.APPROVED, VerificationStatus.REJECTED):
            raise ValueError("status must be APPROVED or REJECTED")
        return v


class SellerAccountStatusUpdate(BaseModel):
    status: FarmerStatus
    note: str | None = Field(None, max_length=500)


class SellerListFilters(BaseModel):
    verification_status: VerificationStatus | None = None
    status: FarmerStatus | None = None
    min_rating: float | None = Field(None, ge=0, le=5)
    created_after: date | None = None
    created_before: date | None = None
    search: str | None = Field(None, max_length=255)
