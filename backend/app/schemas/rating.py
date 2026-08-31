import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.base import ORMBase


class RatingCreate(BaseModel):
    """No `from_user_id` — always the authenticated caller. No `to_user_id`
    either: the target is identified by role (`target` below) so the service
    can verify it's actually a participant in `order_id`, not an arbitrary
    user (IDOR guard, Phase 8 spec §40-41)."""

    order_id: uuid.UUID
    target: str = Field(..., pattern="^(FARMER|DRIVER)$")
    rating: int = Field(..., ge=1, le=5)
    review: str | None = Field(None, max_length=1000)


class RatingRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    from_user_id: uuid.UUID
    to_user_id: uuid.UUID
    rating: int
    review: str | None
    created_at: datetime


class RatableTarget(BaseModel):
    """What GET /ratings/ratable/{order_id} tells the buyer — who they can
    still rate for this order."""

    target: str
    user_id: uuid.UUID
    display_name: str
    already_rated: bool
