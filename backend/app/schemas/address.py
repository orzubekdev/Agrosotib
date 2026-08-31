import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.base import ORMBase

# latitude/longitude are intentionally unconstrained here — AddressService
# validates the range explicitly so it can raise the exact INVALID_LOCATION
# error code (mirrors app/schemas/farm.py's rationale).


class AddressCreate(BaseModel):
    """No `user_id` field — the address always belongs to the authenticated
    buyer making the request; accepting a client-supplied owner would be an
    IDOR hole (Phase 5 spec §11)."""

    title: str | None = Field(None, max_length=100)
    address_line: str = Field(..., max_length=300)
    city: str | None = Field(None, max_length=100)
    district: str | None = Field(None, max_length=100)
    latitude: float
    longitude: float
    is_default: bool = False


class AddressUpdate(BaseModel):
    title: str | None = Field(None, max_length=100)
    address_line: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=100)
    district: str | None = Field(None, max_length=100)
    latitude: float | None = None
    longitude: float | None = None
    is_default: bool | None = None


class AddressRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID | None
    title: str | None
    address_line: str
    city: str | None
    district: str | None
    latitude: float
    longitude: float
    is_default: bool
    created_at: datetime
    updated_at: datetime
