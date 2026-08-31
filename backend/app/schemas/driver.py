import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    DocumentStatus,
    DriverAdminStatus,
    DriverStatus,
    VehicleDocumentType,
    VehicleType,
    VerificationStatus,
)
from app.schemas.base import ORMBase


class DriverProfileUpdate(BaseModel):
    """No `verification_status`/`status`/`rating` — those are system- or
    admin-controlled. No `full_name`/`phone` either — those belong to the
    user's auth identity, not the driver profile (mirrors
    FarmerProfileUpdate, Phase 4 spec §3)."""

    license_number: str | None = Field(None, max_length=50)


class DriverProfileRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str | None
    phone: str
    license_number: str | None
    verification_status: VerificationStatus
    status: DriverStatus
    rating: float
    total_deliveries: int
    acceptance_rate: float
    created_at: datetime
    updated_at: datetime


class DriverStatusUpdate(BaseModel):
    status: DriverStatus

    @field_validator("status")
    @classmethod
    def status_must_be_settable_by_hand(cls, v: DriverStatus) -> DriverStatus:
        if v in (DriverStatus.BUSY, DriverStatus.ON_DELIVERY):
            raise ValueError(f"{v} is set automatically by the delivery lifecycle, not directly")
        return v


class DriverDashboardRead(BaseModel):
    status: DriverStatus
    rating: float
    total_deliveries: int
    today_deliveries: int
    today_earnings: float
    pending_offers: int
    current_delivery_id: uuid.UUID | None


class DriverEarningsRead(BaseModel):
    today_earnings: float
    weekly_earnings: float
    monthly_earnings: float
    total_earnings: float
    completed_deliveries: int


# --- Vehicles ----------------------------------------------------------------


class VehicleCreate(BaseModel):
    """No `driver_id` — always the authenticated driver (IDOR guard, mirrors
    ProductCreate from Phase 6)."""

    vehicle_type: VehicleType
    brand: str | None = Field(None, max_length=100)
    model: str | None = Field(None, max_length=100)
    plate_number: str = Field(..., min_length=2, max_length=20)
    capacity_kg: float = Field(..., gt=0)
    year: int | None = Field(None, ge=1950, le=2100)


class VehicleUpdate(BaseModel):
    brand: str | None = Field(None, max_length=100)
    model: str | None = Field(None, max_length=100)
    capacity_kg: float | None = Field(None, gt=0)
    year: int | None = Field(None, ge=1950, le=2100)
    is_active: bool | None = None


class VehicleRead(ORMBase):
    id: uuid.UUID
    driver_id: uuid.UUID
    vehicle_type: VehicleType
    brand: str | None
    model: str | None
    plate_number: str
    capacity_kg: float
    year: int | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class VehicleDocumentCreate(BaseModel):
    """No `vehicle_id` — taken from the URL path, and ownership of that
    vehicle is checked server-side before this is ever constructed."""

    document_type: VehicleDocumentType
    document_number: str | None = Field(None, max_length=100)
    file_url: str = Field(..., max_length=2000)
    expires_at: datetime | None = None


class VehicleDocumentRead(ORMBase):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    document_type: VehicleDocumentType
    document_number: str | None
    file_url: str
    status: DocumentStatus
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


# --- Admin ---------------------------------------------------------------


class AdminDriverRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    full_name: str | None
    phone: str
    license_number: str | None
    verification_status: VerificationStatus
    status: DriverStatus
    admin_status: DriverAdminStatus
    rating: float
    total_deliveries: int
    acceptance_rate: float
    vehicles_count: int
    created_at: datetime
    updated_at: datetime


class DriverVerificationUpdate(BaseModel):
    status: VerificationStatus
    note: str | None = Field(None, max_length=500)

    @field_validator("status")
    @classmethod
    def status_must_be_decisive(cls, v: VerificationStatus) -> VerificationStatus:
        if v not in (VerificationStatus.APPROVED, VerificationStatus.REJECTED):
            raise ValueError("status must be APPROVED or REJECTED")
        return v


class DriverAdminStatusUpdate(BaseModel):
    """Admin force-setting a driver OFFLINE (e.g. after a complaint) — the
    driver's own POST /driver/status is the normal path (DriverStatusUpdate
    above); this is the admin override, so it may set any value."""

    status: DriverStatus
    note: str | None = Field(None, max_length=500)


class DriverSuspensionUpdate(BaseModel):
    """Phase 11 spec §14 — ACTIVE/SUSPENDED, independent of the operational
    `DriverAdminStatusUpdate` above (see `DriverProfile.admin_status`)."""

    status: DriverAdminStatus
    note: str | None = Field(None, max_length=500)


class DriverListFilters(BaseModel):
    status: DriverStatus | None = None
    admin_status: DriverAdminStatus | None = None
    verification_status: VerificationStatus | None = None
    min_rating: float | None = Field(None, ge=0, le=5)
    vehicle_type: VehicleType | None = None
    created_after: date | None = None
    created_before: date | None = None
    search: str | None = Field(None, max_length=255)
