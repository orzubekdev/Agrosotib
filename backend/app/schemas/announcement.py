import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import AnnouncementTarget
from app.schemas.base import ORMBase


class AnnouncementCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    body: str = Field(..., min_length=1, max_length=5000)
    target: AnnouncementTarget
    scheduled_at: datetime | None = None
    expires_at: datetime | None = None


class AnnouncementRead(ORMBase):
    id: uuid.UUID
    title: str
    body: str
    target: AnnouncementTarget
    scheduled_at: datetime | None
    expires_at: datetime | None
    sent_at: datetime | None
    created_by_admin_id: uuid.UUID | None
    created_at: datetime
