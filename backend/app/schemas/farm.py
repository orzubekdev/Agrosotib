import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

# Latitude/longitude/area are intentionally *not* range-constrained here —
# FarmService validates them explicitly so it can raise the exact
# INVALID_LOCATION / INVALID_AREA error codes the API contract promises,
# rather than a generic Pydantic VALIDATION_ERROR.


class InlineAddressCreate(BaseModel):
    """Create a brand-new address alongside the farm (Phase 4 spec §9)."""

    title: str | None = Field(None, max_length=100)
    address_line: str = Field(..., max_length=300)
    city: str | None = Field(None, max_length=100)
    district: str | None = Field(None, max_length=100)
    latitude: float
    longitude: float


class FarmCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=255)
    description: str | None = Field(None, max_length=1000)
    area_hectare: float | None = None
    latitude: float
    longitude: float
    address_id: uuid.UUID | None = None
    address: InlineAddressCreate | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v


class FarmUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=255)
    description: str | None = Field(None, max_length=1000)
    area_hectare: float | None = None
    latitude: float | None = None
    longitude: float | None = None
    address_id: uuid.UUID | None = None
    address: InlineAddressCreate | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("name cannot be empty")
        return v


class FarmRead(BaseModel):
    id: uuid.UUID
    farmer_id: uuid.UUID
    name: str
    description: str | None
    address_id: uuid.UUID | None
    area_hectare: float | None
    latitude: float | None
    longitude: float | None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
