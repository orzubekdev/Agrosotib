import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import VehicleType
from app.schemas.base import ORMBase


class PricingRuleRead(ORMBase):
    id: uuid.UUID
    name: str
    vehicle_type: VehicleType | None
    min_weight: float | None
    max_weight: float | None
    base_price: float
    per_km_price: float
    weight_fee: float
    time_multiplier: float
    active_from: date | None
    active_to: date | None
    enabled: bool
    created_at: datetime
    updated_at: datetime


class PricingRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    vehicle_type: VehicleType | None = None
    min_weight: float | None = Field(None, ge=0)
    max_weight: float | None = Field(None, ge=0)
    base_price: float = Field(..., ge=0)
    per_km_price: float = Field(..., ge=0)
    weight_fee: float = Field(0, ge=0)
    time_multiplier: float = Field(1.0, gt=0)
    active_from: date | None = None
    active_to: date | None = None
    enabled: bool = True


class PricingRuleUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=150)
    vehicle_type: VehicleType | None = None
    min_weight: float | None = Field(None, ge=0)
    max_weight: float | None = Field(None, ge=0)
    base_price: float | None = Field(None, ge=0)
    per_km_price: float | None = Field(None, ge=0)
    weight_fee: float | None = Field(None, ge=0)
    time_multiplier: float | None = Field(None, gt=0)
    active_from: date | None = None
    active_to: date | None = None
    enabled: bool | None = None


class SurgeRuleRead(ORMBase):
    id: uuid.UUID
    min_demand_supply_ratio: float
    max_demand_supply_ratio: float | None
    multiplier: float
    enabled: bool
    created_at: datetime
    updated_at: datetime


class SurgeRuleCreate(BaseModel):
    min_demand_supply_ratio: float = Field(..., ge=0)
    max_demand_supply_ratio: float | None = Field(None, ge=0)
    multiplier: float = Field(..., gt=0)
    enabled: bool = True


class SurgeRuleUpdate(BaseModel):
    min_demand_supply_ratio: float | None = Field(None, ge=0)
    max_demand_supply_ratio: float | None = Field(None, ge=0)
    multiplier: float | None = Field(None, gt=0)
    enabled: bool | None = None


class PriceSimulateRequest(BaseModel):
    distance_km: float = Field(..., ge=0)
    cargo_weight_kg: float = Field(..., gt=0)
    vehicle_type: VehicleType | None = None
    urgent: bool = False
    on_date: date | None = None


class PriceSimulateResponse(BaseModel):
    base_price: float
    distance_price: float
    weight_price: float
    vehicle_fee: float
    urgency_fee: float
    time_fee: float
    demand_fee: float
    discount: float
    total_price: float
    surge_multiplier: float


class DispatchSimulateRequest(BaseModel):
    pickup_lat: float = Field(..., ge=-90, le=90)
    pickup_lng: float = Field(..., ge=-180, le=180)
    cargo_weight_kg: float = Field(..., gt=0)
    vehicle_type_required: VehicleType | None = None


class DispatchSimulateCandidate(BaseModel):
    driver_id: str
    full_name: str
    rating: float
    distance_km: float
    score: float
