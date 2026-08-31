import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import NotificationType
from app.schemas.base import ORMBase


class NotificationRead(ORMBase):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    data: dict | None
    is_read: bool
    created_at: datetime
    read_at: datetime | None


class UnreadCountRead(BaseModel):
    count: int
