import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.base import ORMBase


class AdminActionCreate(BaseModel):
    admin_user_id: uuid.UUID
    action: str = Field(..., max_length=100)
    entity_type: str = Field(..., max_length=50)
    entity_id: uuid.UUID | None = None
    description: str | None = None


class AdminActionRead(ORMBase):
    id: uuid.UUID
    admin_user_id: uuid.UUID
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    description: str | None
    created_at: datetime
