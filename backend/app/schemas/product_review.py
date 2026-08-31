import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.base import ORMBase


class ProductReviewCreate(BaseModel):
    """No `product_id`/`buyer_id` — both are derived from the order item
    (IDOR guard, same convention as RatingCreate)."""

    rating: int = Field(..., ge=1, le=5)
    comment: str | None = Field(None, max_length=2000)
    images: list[str] | None = Field(None, max_length=10)


class ProductReviewUpdate(BaseModel):
    rating: int | None = Field(None, ge=1, le=5)
    comment: str | None = Field(None, max_length=2000)
    images: list[str] | None = Field(None, max_length=10)


class ReviewBuyerSummary(BaseModel):
    id: uuid.UUID
    company_name: str


class ProductReviewRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID
    buyer_id: uuid.UUID
    order_item_id: uuid.UUID
    rating: int
    comment: str | None
    images: list[str] | None
    created_at: datetime
    updated_at: datetime


class ProductReviewListItem(BaseModel):
    """Public-facing review row (spec §59 `GET /products/{id}/reviews`) —
    shows the buyer's company name, not their id-only profile."""

    id: uuid.UUID
    buyer: ReviewBuyerSummary
    rating: int
    comment: str | None
    images: list[str] | None
    created_at: datetime
