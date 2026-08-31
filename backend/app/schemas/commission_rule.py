import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.models.enums import RecipientType
from app.schemas.base import ORMBase


class CommissionRuleCreate(BaseModel):
    seller_type: RecipientType
    category_id: uuid.UUID | None = None
    percentage: float | None = Field(None, ge=0, le=1)
    fixed_amount: float | None = Field(None, ge=0)
    min_amount: float | None = Field(None, ge=0)
    max_amount: float | None = Field(None, ge=0)
    active_from: date | None = None
    active_to: date | None = None
    enabled: bool = True


class CommissionRuleUpdate(BaseModel):
    percentage: float | None = Field(None, ge=0, le=1)
    fixed_amount: float | None = Field(None, ge=0)
    min_amount: float | None = Field(None, ge=0)
    max_amount: float | None = Field(None, ge=0)
    active_from: date | None = None
    active_to: date | None = None
    enabled: bool | None = None


class CommissionRuleRead(ORMBase):
    id: uuid.UUID
    seller_type: RecipientType
    category_id: uuid.UUID | None
    percentage: Decimal | None
    fixed_amount: Decimal | None
    min_amount: Decimal | None
    max_amount: Decimal | None
    active_from: date | None
    active_to: date | None
    enabled: bool
    created_at: datetime
    updated_at: datetime
