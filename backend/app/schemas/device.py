import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import DevicePlatform
from app.schemas.base import ORMBase


class DeviceRegisterRequest(BaseModel):
    device_token: str = Field(..., min_length=1, max_length=255)
    platform: DevicePlatform


class DeviceRead(ORMBase):
    id: uuid.UUID
    platform: DevicePlatform
    is_active: bool
    last_seen_at: datetime
    created_at: datetime
