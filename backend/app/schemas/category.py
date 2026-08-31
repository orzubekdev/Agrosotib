import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.base import ORMBase


class ProductCategoryCreate(BaseModel):
    """Admin-only (Phase 6 spec §11 / Phase 11 spec §18)."""

    name: str = Field(..., min_length=2, max_length=100)
    slug: str | None = Field(None, max_length=120)
    description: str | None = None
    parent_id: uuid.UUID | None = None
    image_url: str | None = Field(None, max_length=2000)
    sort_order: int = 0

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v


class ProductCategoryUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=100)
    description: str | None = None
    is_active: bool | None = None
    parent_id: uuid.UUID | None = None
    image_url: str | None = Field(None, max_length=2000)
    sort_order: int | None = None


class ProductCategoryRead(ORMBase):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    is_active: bool
    parent_id: uuid.UUID | None
    image_url: str | None
    sort_order: int
    created_at: datetime
    updated_at: datetime


class ProductCategoryTreeRead(BaseModel):
    """Nested parent-child shape (spec §16) — built from the same flat
    `list_active()` rows as the plain `GET /categories`, just reshaped."""

    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    image_url: str | None
    sort_order: int
    children: list["ProductCategoryTreeRead"] = []


ProductCategoryTreeRead.model_rebuild()
