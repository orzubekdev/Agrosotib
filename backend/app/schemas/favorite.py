import uuid
from datetime import datetime

from pydantic import BaseModel, model_validator

from app.models.enums import ProductStatus, ProductUnit, VerificationStatus
from app.schemas.base import ORMBase


class FavoriteCreate(BaseModel):
    buyer_id: uuid.UUID
    product_id: uuid.UUID | None = None
    farmer_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def exactly_one_target(self) -> "FavoriteCreate":
        if (self.product_id is None) == (self.farmer_id is None):
            raise ValueError("Exactly one of product_id or farmer_id must be set")
        return self


class FavoriteRead(ORMBase):
    id: uuid.UUID
    buyer_id: uuid.UUID
    product_id: uuid.UUID | None
    farmer_id: uuid.UUID | None
    created_at: datetime


class FavoriteFarmerRead(BaseModel):
    """A favorited farmer, resolved to what a buyer actually wants to see —
    not just the bare `favorites` row."""

    id: uuid.UUID  # the favorite record's id
    farmer_id: uuid.UUID
    business_name: str
    rating: float
    verification_status: VerificationStatus
    created_at: datetime


class FavoriteProductRead(BaseModel):
    """Product favorites resolve fully once Phase 6 adds product listing —
    the shape is ready now (Phase 5 spec §28)."""

    id: uuid.UUID
    product_id: uuid.UUID
    name: str
    price: float
    unit: ProductUnit
    status: ProductStatus
    created_at: datetime
