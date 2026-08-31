from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import SettingValueType
from app.schemas.base import ORMBase


class PlatformSettingUpdate(BaseModel):
    value: str = Field(..., max_length=2000)


class PlatformSettingRead(ORMBase):
    key: str
    value: str
    type: SettingValueType
    description: str | None
    updated_at: datetime


class FeatureFlagUpdate(BaseModel):
    is_enabled: bool


class FeatureFlagRead(ORMBase):
    key: str
    name: str
    is_enabled: bool
    description: str | None
    updated_at: datetime


class MaintenanceModeRead(BaseModel):
    enabled: bool
