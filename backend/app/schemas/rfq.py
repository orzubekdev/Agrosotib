import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import QuoteStatus, RfqStatus
from app.schemas.base import ORMBase


class RfqCreate(BaseModel):
    product_id: uuid.UUID
    quantity: float = Field(..., gt=0)
    target_price: float | None = Field(None, gt=0)
    delivery_location_id: uuid.UUID | None = None
    required_date: date | None = None
    note: str | None = Field(None, max_length=1000)


class RfqProductSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    unit: str


class RfqRead(ORMBase):
    id: uuid.UUID
    buyer_id: uuid.UUID
    product_id: uuid.UUID
    product: RfqProductSummary
    quantity: float
    target_price: float | None
    delivery_location_id: uuid.UUID | None
    required_date: date | None
    note: str | None
    status: RfqStatus
    quote_count: int = 0
    created_at: datetime
    updated_at: datetime


class QuoteCreate(BaseModel):
    price: float = Field(..., gt=0)
    delivery_fee: float | None = Field(None, ge=0)
    valid_until: datetime | None = None
    note: str | None = Field(None, max_length=1000)


class FarmerSummaryForQuote(BaseModel):
    id: uuid.UUID
    business_name: str
    rating: float


class QuoteRead(ORMBase):
    id: uuid.UUID
    rfq_id: uuid.UUID
    farmer_id: uuid.UUID
    farmer: FarmerSummaryForQuote
    price: float
    delivery_fee: float | None
    valid_until: datetime | None
    note: str | None
    status: QuoteStatus
    created_at: datetime
    updated_at: datetime


class QuoteAcceptRequest(BaseModel):
    """Only needed when the quote includes delivery — a pickup-only
    acceptance omits this."""

    delivery_address_id: uuid.UUID | None = None


def to_rfq_read(rfq) -> RfqRead:
    """Shared ORM -> schema mapping — used by both the buyer-facing
    (`rfqs.py`) and farmer-facing (`farmer_rfqs.py`) routers so the shape
    can't drift between the two."""
    return RfqRead(
        id=rfq.id,
        buyer_id=rfq.buyer_id,
        product_id=rfq.product_id,
        product=RfqProductSummary(
            id=rfq.product.id,
            name=rfq.product.name,
            slug=rfq.product.slug,
            unit=rfq.product.unit.value,
        ),
        quantity=float(rfq.quantity),
        target_price=float(rfq.target_price) if rfq.target_price is not None else None,
        delivery_location_id=rfq.delivery_location_id,
        required_date=rfq.required_date,
        note=rfq.note,
        status=rfq.status,
        quote_count=len(rfq.quotes),
        created_at=rfq.created_at,
        updated_at=rfq.updated_at,
    )


def to_quote_read(quote) -> QuoteRead:
    return QuoteRead(
        id=quote.id,
        rfq_id=quote.rfq_id,
        farmer_id=quote.farmer_id,
        farmer=FarmerSummaryForQuote(
            id=quote.farmer.id,
            business_name=quote.farmer.business_name,
            rating=float(quote.farmer.rating),
        ),
        price=float(quote.price),
        delivery_fee=float(quote.delivery_fee) if quote.delivery_fee is not None else None,
        valid_until=quote.valid_until,
        note=quote.note,
        status=quote.status,
        created_at=quote.created_at,
        updated_at=quote.updated_at,
    )
