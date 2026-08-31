import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import DocumentStatus, FarmerDocumentType
from app.schemas.base import ORMBase


class FarmerDocumentCreate(BaseModel):
    """No `farmer_id` — taken from the authenticated farmer, mirrors
    `VehicleDocumentCreate` (Phase 8)."""

    document_type: FarmerDocumentType
    document_number: str | None = Field(None, max_length=100)
    file_url: str = Field(..., max_length=2000)
    expires_at: datetime | None = None


class FarmerDocumentRead(ORMBase):
    id: uuid.UUID
    farmer_id: uuid.UUID
    document_type: FarmerDocumentType
    document_number: str | None
    file_url: str
    status: DocumentStatus
    expires_at: datetime | None
    created_at: datetime
