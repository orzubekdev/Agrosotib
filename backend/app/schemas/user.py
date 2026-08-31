import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import UserRole
from app.schemas.base import ORMBase


class UserCreate(BaseModel):
    phone: str = Field(..., max_length=20)
    full_name: str | None = Field(None, max_length=255)
    role: UserRole


class UserUpdate(BaseModel):
    full_name: str | None = Field(None, max_length=255)
    is_active: bool | None = None
    is_verified: bool | None = None


class UserRead(ORMBase):
    id: uuid.UUID
    phone: str
    full_name: str | None
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime
