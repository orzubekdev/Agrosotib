"""`/marketplace/*` (Phase 12 spec §1-13, §54) — thin aliases over the same
services `/products`, `/categories`, and `/farmers/{id}` already use (Phase
4/6), so the marketplace surface and the pre-existing one never drift into
two different implementations. Kept as a separate router (rather than
renaming the existing routes) to avoid touching every already-shipped
frontend page that links to `/products`."""

import uuid

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_buyer_id_optional
from app.core.redis import get_redis
from app.core.request_utils import require_search_rate_limit
from app.models.enums import ProductUnit, QualityGrade
from app.schemas.category import ProductCategoryRead
from app.schemas.farmer import PublicFarmerProfileRead
from app.schemas.pagination import Page
from app.schemas.product import (
    ProductDetailRead,
    ProductListItem,
    ProductSearchFilters,
    ProductSort,
    ProductSuggestion,
)
from app.services.category_service import CategoryService
from app.services.farmer_service import FarmerService
from app.services.product_search_service import ProductSearchService

router = APIRouter(prefix="/marketplace", tags=["marketplace"])


def get_search_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> ProductSearchService:
    return ProductSearchService(db, redis_client)


def get_category_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> CategoryService:
    return CategoryService(db, redis_client)


def get_farmer_service(db: Session = Depends(get_db)) -> FarmerService:
    return FarmerService(db)


def _filters(
    q: str | None = None,
    category_id: uuid.UUID | None = None,
    farmer_id: uuid.UUID | None = None,
    min_price: float | None = Query(None, ge=0),
    max_price: float | None = Query(None, ge=0),
    min_quantity: float | None = Query(None, ge=0),
    max_quantity: float | None = Query(None, ge=0),
    unit: ProductUnit | None = None,
    city: str | None = None,
    district: str | None = None,
    delivery_available: bool | None = None,
    pickup_available: bool | None = None,
    min_farmer_rating: float | None = Query(None, ge=0, le=5),
    quality_grade: QualityGrade | None = None,
    harvest_within_days: int | None = Query(None, gt=0),
    lat: float | None = None,
    lng: float | None = None,
    radius_km: float | None = Query(None, gt=0),
    sort: ProductSort = ProductSort.NEWEST,
) -> ProductSearchFilters:
    return ProductSearchFilters(
        q=q,
        category_id=category_id,
        farmer_id=farmer_id,
        min_price=min_price,
        max_price=max_price,
        min_quantity=min_quantity,
        max_quantity=max_quantity,
        unit=unit,
        city=city,
        district=district,
        delivery_available=delivery_available,
        pickup_available=pickup_available,
        min_farmer_rating=min_farmer_rating,
        quality_grade=quality_grade,
        harvest_within_days=harvest_within_days,
        lat=lat,
        lng=lng,
        radius_km=radius_km,
        sort=sort,
    )


@router.get(
    "/products",
    response_model=Page[ProductListItem],
    summary="Marketplace product list (filter + sort)",
    description="Only APPROVED+ACTIVE products (spec §2) — same filters as GET /products.",
)
def list_products(
    filters: ProductSearchFilters = Depends(_filters),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer_id: uuid.UUID | None = Depends(get_current_buyer_id_optional),
    service: ProductSearchService = Depends(get_search_service),
) -> Page[ProductListItem]:
    return service.search(filters, page=page, page_size=page_size, buyer_id=buyer_id)


@router.get(
    "/products/{product_id}",
    response_model=ProductDetailRead,
    summary="Product detail (id-based)",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_product(
    product_id: uuid.UUID, service: ProductSearchService = Depends(get_search_service)
) -> ProductDetailRead:
    return service.get_detail_by_id(product_id)


@router.get(
    "/categories", response_model=list[ProductCategoryRead], summary="Active product categories"
)
def list_categories(
    service: CategoryService = Depends(get_category_service),
) -> list[ProductCategoryRead]:
    return service.list_active_cached()


@router.get(
    "/search",
    response_model=Page[ProductListItem],
    summary="Full-text marketplace search",
    description=("`q` required — PostgreSQL FTS + name/category/description ranking (spec §3-5)."),
)
def search(
    q: str = Query(..., min_length=1),
    filters: ProductSearchFilters = Depends(_filters),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    buyer_id: uuid.UUID | None = Depends(get_current_buyer_id_optional),
    service: ProductSearchService = Depends(get_search_service),
    _rate_limit: None = Depends(require_search_rate_limit),
) -> Page[ProductListItem]:
    filters.q = q
    return service.search(filters, page=page, page_size=page_size, buyer_id=buyer_id)


@router.get(
    "/search/suggestions",
    response_model=list[ProductSuggestion],
    summary="Search autocomplete suggestions (spec §6)",
)
def suggestions(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(8, ge=1, le=20),
    service: ProductSearchService = Depends(get_search_service),
    _rate_limit: None = Depends(require_search_rate_limit),
) -> list[ProductSuggestion]:
    return service.suggest(q, limit=limit)


@router.get(
    "/farmers/{farmer_id}",
    response_model=PublicFarmerProfileRead,
    summary="Public farmer profile (spec §13)",
    responses={404: {"description": "FARMER_NOT_FOUND"}},
)
def farmer_profile(
    farmer_id: uuid.UUID, service: FarmerService = Depends(get_farmer_service)
) -> PublicFarmerProfileRead:
    return service.get_public_profile(farmer_id)
