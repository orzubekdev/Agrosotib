import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import DisputeReason, DisputeResolutionAction, DisputeStatus
from app.schemas.base import ORMBase


class DisputeCreate(BaseModel):
    reason: DisputeReason
    description: str | None = Field(None, max_length=1000)


class DisputeResolveRequest(BaseModel):
    action: DisputeResolutionAction
    note: str = Field(..., min_length=1, max_length=500)
    # Only used for PARTIAL_REFUND; ignored otherwise.
    amount: float | None = Field(None, gt=0)


class DisputeRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    payment_id: uuid.UUID | None
    opened_by_user_id: uuid.UUID
    reason: DisputeReason
    description: str | None
    status: DisputeStatus
    resolution_action: DisputeResolutionAction | None
    resolution_note: str | None
    resolved_by_admin_id: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
