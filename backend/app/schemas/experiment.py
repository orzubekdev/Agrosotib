import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ExperimentStatus
from app.schemas.base import ORMBase


class ExperimentVariantCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=50)
    weight: int = Field(1, ge=1)


class ExperimentCreate(BaseModel):
    key: str = Field(..., min_length=1, max_length=100)
    name: str = Field(..., min_length=1, max_length=255)
    variants: list[ExperimentVariantCreate] = Field(..., min_length=2)


class ExperimentRead(ORMBase):
    id: uuid.UUID
    key: str
    name: str
    status: ExperimentStatus
    started_at: datetime | None
    ended_at: datetime | None
    created_at: datetime
