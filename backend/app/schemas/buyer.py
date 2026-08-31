import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import BusinessType, BuyerStatus, VerificationStatus
from app.schemas.base import ORMBase


class BuyerProfileUpdate(BaseModel):
    """Phone is deliberately absent — it belongs to the user's auth identity,
    not the business profile (Phase 5 spec §3, mirrors farmer's rule)."""

    company_name: str | None = Field(None, min_length=2, max_length=150)
    business_type: BusinessType | None = None
    tax_id: str | None = Field(None, max_length=50)
    description: str | None = Field(None, max_length=1000)

    @field_validator("company_name")
    @classmethod
    def strip_company_name(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("company_name cannot be empty")
        return v

    @field_validator("tax_id")
    @classmethod
    def strip_tax_id(cls, v: str | None) -> str | None:
        return v.strip() or None if v is not None else v


class BuyerProfileRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    company_name: str
    business_type: BusinessType
    tax_id: str | None
    description: str | None
    phone: str
    full_name: str | None
    rating: float
    status: BuyerStatus
    created_at: datetime
    updated_at: datetime


class BuyerDashboardResponse(BaseModel):
    total_orders: int
    pending_orders: int
    completed_orders: int
    cancelled_orders: int
    total_spent: float
    favorite_products: int
    favorite_farmers: int
    saved_addresses: int
    rating: float
    profile_completion_percentage: int


# --- Admin -----------------------------------------------------------------


class AdminBuyerRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    company_name: str
    business_type: BusinessType
    tax_id: str | None
    description: str | None
    phone: str
    full_name: str | None
    rating: float
    status: BuyerStatus
    verification_status: VerificationStatus
    created_at: datetime
    updated_at: datetime


class BuyerVerificationUpdate(BaseModel):
    status: VerificationStatus
    note: str | None = Field(None, max_length=500)


class BuyerStatusUpdate(BaseModel):
    status: BuyerStatus
    note: str | None = Field(None, max_length=500)


class BuyerListFilters(BaseModel):
    business_type: BusinessType | None = None
    status: BuyerStatus | None = None
    min_rating: float | None = Field(None, ge=0, le=5)
    created_after: date | None = None
    created_before: date | None = None
    search: str | None = Field(None, max_length=255)
