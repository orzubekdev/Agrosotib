import enum
import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    InventoryTransactionType,
    ProductModerationStatus,
    ProductRejectionReason,
    ProductReportReason,
    ProductStatus,
    ProductUnit,
    QualityGrade,
    VerificationStatus,
)
from app.schemas.base import ORMBase

# price/available_quantity/minimum_order_quantity already have DB-level CHECK
# constraints (> 0 / >= 0 / > 0) — Pydantic mirrors them here so bad input is
# rejected before it ever reaches the database.


class ProductSort(str, enum.Enum):
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    DISTANCE = "distance"
    RATING = "rating"
    NEWEST = "newest"
    POPULAR = "popular"
    # Phase 17 spec §23 — explicit alias for the relevance-tier ranking the
    # search service already applies by default when a query is present
    # and no other sort was requested; naming it lets a client ask for it
    # even alongside an explicit `q`-less filter-only search.
    BEST_MATCH = "best_match"


class StockDisplay(str, enum.Enum):
    """Spec §58-59 — never the exact `available_quantity` number unless the
    caller is the owning farmer or an admin; computed, not stored."""

    IN_STOCK = "IN_STOCK"
    LOW_STOCK = "LOW_STOCK"
    OUT_OF_STOCK = "OUT_OF_STOCK"


def stock_display_for(status: ProductStatus, available_quantity: float) -> StockDisplay:
    if status == ProductStatus.OUT_OF_STOCK or available_quantity <= 0:
        return StockDisplay.OUT_OF_STOCK
    from app.core.config import get_settings

    if available_quantity <= get_settings().low_stock_threshold:
        return StockDisplay.LOW_STOCK
    return StockDisplay.IN_STOCK


class ProductPriceTierCreate(BaseModel):
    min_quantity: float = Field(..., gt=0)
    max_quantity: float | None = Field(None, gt=0)
    price_per_unit: float = Field(..., gt=0)


class ProductPriceTierRead(ORMBase):
    id: uuid.UUID
    min_quantity: float
    max_quantity: float | None
    price_per_unit: float


class ProductCreate(BaseModel):
    """No `farmer_id` — the product always belongs to the authenticated
    farmer (IDOR guard, mirrors AddressCreate from Phase 5). No `slug` — it's
    generated from `name` (Phase 6 spec §13)."""

    name: str = Field(..., min_length=2, max_length=150)
    category_id: uuid.UUID
    farm_id: uuid.UUID | None = None
    description: str | None = Field(None, max_length=2000)
    price: float = Field(..., gt=0)
    currency: str = Field("UZS", max_length=3)
    unit: ProductUnit
    available_quantity: float = Field(..., ge=0)
    minimum_order_quantity: float = Field(..., gt=0)
    harvest_date: date | None = None
    expiry_date: date | None = None
    quality_grade: QualityGrade | None = None
    # NULL = default from the farm's own address at creation time
    # (ProductService._default_origin_region) — an explicit override here
    # skips that default.
    origin_region: str | None = Field(None, max_length=100)
    # Phase 24 — generic, category-agnostic specs (brand/RAM/storage,
    # material/size/color, grade/weight, ...). `dict[str, Any]` is enough to
    # reject a non-object payload (a bare list/string/number fails Pydantic's
    # dict coercion) without a bespoke attribute-definition/validation engine.
    attributes: dict[str, Any] | None = None
    delivery_available: bool = True
    pickup_available: bool = True
    # The farmer's *request* — actually honored only if they're
    # APPROVED+ACTIVE (ProductService), otherwise forced to DRAFT regardless.
    status: ProductStatus = ProductStatus.ACTIVE

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name cannot be empty")
        return v

    @field_validator("description")
    @classmethod
    def strip_description(cls, v: str | None) -> str | None:
        return v.strip() if v else v

    @field_validator("status")
    @classmethod
    def status_must_be_a_valid_initial_state(cls, v: ProductStatus) -> ProductStatus:
        if v not in (ProductStatus.DRAFT, ProductStatus.ACTIVE):
            raise ValueError("status must be DRAFT or ACTIVE at creation")
        return v


class ProductUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=150)
    category_id: uuid.UUID | None = None
    farm_id: uuid.UUID | None = None
    description: str | None = Field(None, max_length=2000)
    price: float | None = Field(None, gt=0)
    unit: ProductUnit | None = None
    available_quantity: float | None = Field(None, ge=0)
    minimum_order_quantity: float | None = Field(None, gt=0)
    harvest_date: date | None = None
    expiry_date: date | None = None
    quality_grade: QualityGrade | None = None
    origin_region: str | None = Field(None, max_length=100)
    attributes: dict[str, Any] | None = None
    delivery_available: bool | None = None
    pickup_available: bool | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str | None) -> str | None:
        if v is not None:
            v = v.strip()
            if not v:
                raise ValueError("name cannot be empty")
        return v


class ProductStatusUpdate(BaseModel):
    status: ProductStatus

    @field_validator("status")
    @classmethod
    def status_must_be_settable_by_hand(cls, v: ProductStatus) -> ProductStatus:
        if v == ProductStatus.OUT_OF_STOCK:
            raise ValueError(
                "OUT_OF_STOCK is set automatically from available_quantity, not directly"
            )
        return v


class ProductImageRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID
    image_url: str
    sort_order: int
    is_primary: bool
    created_at: datetime


class CategorySummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str


class FarmerSummary(BaseModel):
    """Public-safe — no phone, no financials (Phase 6 spec §15)."""

    id: uuid.UUID
    business_name: str
    rating: float
    verification_status: VerificationStatus


class FarmSummary(BaseModel):
    """No exact coordinates — mirrors the public farmer profile's
    city/district-only rule (Phase 4 spec §10)."""

    id: uuid.UUID
    name: str
    city: str | None
    district: str | None


class FarmerProductRead(ORMBase):
    """The farmer's own view of their product — includes status/view_count,
    which the public schemas below deliberately omit or reshape."""

    id: uuid.UUID
    farmer_id: uuid.UUID
    farm_id: uuid.UUID | None
    category_id: uuid.UUID
    name: str
    slug: str
    description: str | None
    price: float
    currency: str
    unit: ProductUnit
    available_quantity: float
    minimum_order_quantity: float
    harvest_date: date | None
    expiry_date: date | None
    quality_grade: QualityGrade | None
    origin_region: str | None
    attributes: dict[str, Any] | None
    sku: str | None
    delivery_available: bool
    pickup_available: bool
    status: ProductStatus
    view_count: int
    images: list[ProductImageRead] = []
    price_tiers: list[ProductPriceTierRead] = []
    created_at: datetime
    updated_at: datetime


class ProductListItem(BaseModel):
    """One row of a public list/search result — the "product card" shape
    (Phase 6 spec §34, Phase 12 spec §1: also minimum_order + delivery
    availability so the card doesn't need a follow-up detail fetch)."""

    id: uuid.UUID
    name: str
    slug: str
    price: float
    currency: str
    unit: ProductUnit
    available_quantity: float
    minimum_order_quantity: float
    delivery_available: bool
    pickup_available: bool
    image_url: str | None
    farmer: FarmerSummary
    average_rating: float | None = None
    review_count: int = 0
    distance_km: float | None = None
    quality_grade: QualityGrade | None = None
    stock_display: StockDisplay
    created_at: datetime


class ProductDetailRead(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    price: float
    currency: str
    unit: ProductUnit
    available_quantity: float
    minimum_order_quantity: float
    harvest_date: date | None
    expiry_date: date | None
    quality_grade: QualityGrade | None
    origin_region: str | None
    attributes: dict[str, Any] | None
    sku: str | None
    delivery_available: bool
    pickup_available: bool
    images: list[ProductImageRead]
    category: CategorySummary
    farmer: FarmerSummary
    farm: FarmSummary | None
    price_tiers: list[ProductPriceTierRead] = []
    stock_display: StockDisplay
    # `rating` is the farmer's own aggregate rating (trust signal, spec §12
    # of Phase 6) — `average_rating`/`review_count` below are this specific
    # product's own review aggregate (Phase 12 spec §14-15), a different
    # number that can legitimately differ from the farmer's.
    rating: float
    average_rating: float | None
    review_count: int
    created_at: datetime


class ProductSearchFilters(BaseModel):
    q: str | None = None
    category_id: uuid.UUID | None = None
    farmer_id: uuid.UUID | None = None
    min_price: float | None = Field(None, ge=0)
    max_price: float | None = Field(None, ge=0)
    min_quantity: float | None = Field(None, ge=0)
    max_quantity: float | None = Field(None, ge=0)
    unit: ProductUnit | None = None
    city: str | None = None
    district: str | None = None
    delivery_available: bool | None = None
    pickup_available: bool | None = None
    min_farmer_rating: float | None = Field(None, ge=0, le=5)
    quality_grade: QualityGrade | None = None
    # Freshness filter (spec §57) — "harvested within the last N days."
    harvest_within_days: int | None = Field(None, gt=0)
    lat: float | None = None
    lng: float | None = None
    radius_km: float | None = Field(None, gt=0)
    sort: ProductSort = ProductSort.NEWEST


class ProductSuggestion(BaseModel):
    """One row of `GET /marketplace/search/suggestions` (spec §6) — just
    enough for an autocomplete dropdown, not a full product card."""

    id: uuid.UUID
    name: str
    slug: str


class ProductModerationUpdate(BaseModel):
    """Admin moderation action (Phase 11 spec §16-17)."""

    status: ProductModerationStatus
    rejection_reason: ProductRejectionReason | None = None

    @field_validator("status")
    @classmethod
    def status_must_be_decisive(cls, v: ProductModerationStatus) -> ProductModerationStatus:
        if v == ProductModerationStatus.PENDING:
            raise ValueError("status must be APPROVED, REJECTED, or SUSPENDED")
        return v


class ProductPriceHistoryRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID
    old_price: float
    new_price: float
    changed_by: uuid.UUID
    created_at: datetime


class InventoryTransactionRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID
    type: InventoryTransactionType
    quantity: float
    reference_id: uuid.UUID | None
    created_at: datetime


class ProductReportCreate(BaseModel):
    reason: ProductReportReason
    note: str | None = Field(None, max_length=1000)


class ProductReportRead(ORMBase):
    id: uuid.UUID
    product_id: uuid.UUID
    reporter_id: uuid.UUID
    reason: ProductReportReason
    note: str | None
    created_at: datetime


class AdminProductRead(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    status: ProductStatus
    moderation_status: ProductModerationStatus
    rejection_reason: ProductRejectionReason | None
    price: float
    farmer_id: uuid.UUID
    farmer_business_name: str
    attributes: dict[str, Any] | None
    created_at: datetime
