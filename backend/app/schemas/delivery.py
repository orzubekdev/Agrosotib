import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import (
    DeliveryRequestStatus,
    DriverCancellationReason,
    DriverOfferStatus,
    OrderStatus,
    RejectionReason,
    VehicleType,
)
from app.schemas.base import ORMBase

# No DeliveryRequestCreate / DriverOfferCreate here — both are created
# internally (CheckoutService at checkout time, Phase 7; DriverMatchingService
# at search time, Phase 8), never from a client-supplied payload. Accepting
# driver_id/delivery_request_id from a request body would be an IDOR hole.


class OfferRejectRequest(BaseModel):
    reason: RejectionReason


class DriverCancelDeliveryRequest(BaseModel):
    reason: DriverCancellationReason


class DeliveryCompleteRequest(BaseModel):
    delivery_code: str = Field(..., min_length=4, max_length=6)


class LocationUpdate(BaseModel):
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    accuracy: float | None = Field(None, ge=0)
    speed: float | None = Field(None, ge=0)
    heading: float | None = Field(None, ge=0, le=360)


class PointRead(BaseModel):
    latitude: float
    longitude: float


class OrderSummaryForDriver(BaseModel):
    """What a driver needs to know about the order they're delivering — no
    buyer/farmer financial data, just pickup/dropoff identity (spec §42:
    "Sensitive data yuborma")."""

    order_number: str
    pickup_address_line: str
    delivery_address_line: str | None
    buyer_note: str | None


class DriverOfferRead(ORMBase):
    id: uuid.UUID
    delivery_request_id: uuid.UUID
    status: DriverOfferStatus
    offered_price: float
    distance_to_pickup_km: float | None
    # Phase 13 spec §33-35 — the driver's own cut, visible before accept,
    # not just the full delivery price. `driver_earning` is None only for
    # offers created before this phase (never recomputed retroactively).
    driver_earning: float | None
    estimated_arrival_minutes: float | None
    rejection_reason: RejectionReason | None
    sent_at: datetime
    responded_at: datetime | None


class DriverOfferJobCard(BaseModel):
    """The offer card a driver sees — pickup/destination summary, distance,
    cargo, price, and how long they have left to respond (Phase 8 spec §62)."""

    offer: DriverOfferRead
    order: OrderSummaryForDriver
    pickup: PointRead
    destination: PointRead
    distance_km: float | None
    cargo_weight_kg: float
    vehicle_type_required: VehicleType | None
    expires_at: datetime


class DeliveryRequestRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    cargo_weight_kg: float
    cargo_volume: float | None
    vehicle_type_required: VehicleType | None
    distance_km: float | None
    base_price: float | None
    distance_price: float | None
    weight_price: float | None
    vehicle_fee: float | None
    urgency_fee: float | None
    time_fee: float | None
    demand_fee: float | None
    discount: float | None
    total_price: float | None
    pricing_version: int
    currency: str
    status: DeliveryRequestStatus
    created_at: datetime
    updated_at: datetime


class DriverDeliveryRead(BaseModel):
    """Driver's own view of their current/past assignment."""

    assignment_id: uuid.UUID
    delivery_request: DeliveryRequestRead
    order: OrderSummaryForDriver
    pickup: PointRead
    destination: PointRead
    order_status: OrderStatus
    assigned_at: datetime
    accepted_at: datetime | None
    started_at: datetime | None
    completed_at: datetime | None
    proof_photo_url: str | None = None
    proof_signature_url: str | None = None


class BuyerDriverLocationRead(BaseModel):
    """Buyer-facing live tracking (Phase 8 spec §45-46) — only exposed while
    a driver is assigned and the delivery is still active."""

    driver_full_name: str | None
    driver_rating: float
    vehicle_type: VehicleType | None
    vehicle_plate_number: str
    latitude: float | None
    longitude: float | None
    updated_at: datetime | None
    eta_minutes: float | None
    delivery_status: DeliveryRequestStatus


# --- Admin -----------------------------------------------------------------


class AdminDeliveryRead(ORMBase):
    id: uuid.UUID
    order_id: uuid.UUID
    status: DeliveryRequestStatus
    cargo_weight_kg: float
    vehicle_type_required: VehicleType | None
    distance_km: float | None
    base_price: float | None
    distance_price: float | None
    weight_price: float | None
    vehicle_fee: float | None
    urgency_fee: float | None
    time_fee: float | None
    demand_fee: float | None
    discount: float | None
    total_price: float | None
    pricing_version: int
    search_attempts: int
    created_at: datetime
    updated_at: datetime


class DispatchLogRead(ORMBase):
    id: uuid.UUID
    delivery_request_id: uuid.UUID
    driver_id: uuid.UUID | None
    action: str
    score: float | None
    price: float | None
    reason: str | None
    created_at: datetime
