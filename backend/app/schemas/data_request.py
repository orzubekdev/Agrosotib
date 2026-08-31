import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import DataRequestStatus, DataRequestType
from app.schemas.base import ORMBase


class DataDeletionRequestCreate(BaseModel):
    note: str | None = Field(None, max_length=500)


class DataRequestProcessRequest(BaseModel):
    approve: bool
    note: str | None = Field(None, max_length=500)


class DataRequestRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    type: DataRequestType
    status: DataRequestStatus
    note: str | None
    export_file_path: str | None
    processed_at: datetime | None
    created_at: datetime
