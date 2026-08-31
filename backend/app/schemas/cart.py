import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ProductUnit


class CartItemCreate(BaseModel):
    product_id: uuid.UUID
    quantity: float = Field(..., gt=0)


class CartItemUpdate(BaseModel):
    quantity: float = Field(..., gt=0)


class CartProductSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    unit: ProductUnit
    current_price: float
    available_quantity: float
    minimum_order_quantity: float
    is_active: bool
    image_url: str | None


class CartItemRead(BaseModel):
    id: uuid.UUID
    cart_id: uuid.UUID
    product_id: uuid.UUID
    quantity: float
    price_snapshot: float
    subtotal: float
    price_changed: bool
    product: CartProductSummary
    created_at: datetime
    updated_at: datetime


class CartRead(BaseModel):
    id: uuid.UUID
    buyer_id: uuid.UUID
    items: list[CartItemRead]
    items_total: float
    farmers_count: int
    created_at: datetime
    updated_at: datetime


class CartValidationIssue(BaseModel):
    cart_item_id: uuid.UUID
    product_id: uuid.UUID
    code: str
    message: str


class CartValidationResult(BaseModel):
    """Checkout hasn't been built yet (Phase 7) — this is the pre-check the
    future checkout endpoint will call first (Phase 6 spec §28)."""

    is_valid: bool
    issues: list[CartValidationIssue]
