import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ComplaintCategory, ComplaintStatus
from app.schemas.base import ORMBase


class ComplaintCreate(BaseModel):
    order_id: uuid.UUID
    created_by_user_id: uuid.UUID
    against_user_id: uuid.UUID | None = None
    reason: str = Field(..., max_length=255)
    description: str | None = None


class DriverComplaintCreate(BaseModel):
    """Buyer-facing endpoint payload (Phase 13 spec §57) — deliberately no
    `created_by_user_id`/`against_user_id`: the buyer is always the caller,
    and the driver is always whoever is (or was) assigned to `order_id`'s
    delivery, both resolved server-side (IDOR guard — the older
    `ComplaintCreate` above accepts either as raw client input and is kept
    only for whatever future admin-side use might need that flexibility,
    never wired to a buyer-facing route)."""

    order_id: uuid.UUID
    category: ComplaintCategory
    description: str | None = Field(None, max_length=2000)


class ComplaintUpdate(BaseModel):
    status: ComplaintStatus | None = None
    admin_note: str | None = None


class ComplaintRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    created_by_user_id: uuid.UUID
    against_user_id: uuid.UUID | None
    category: ComplaintCategory | None
    reason: str
    description: str | None
    status: ComplaintStatus
    admin_note: str | None
    created_at: datetime
    updated_at: datetime
