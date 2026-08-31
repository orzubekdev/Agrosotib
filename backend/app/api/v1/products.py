"""Public marketplace — list/search/filter/sort + product detail. No auth
required; only ACTIVE products are ever visible here (Phase 6 spec §14-20)."""

import uuid

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_buyer_id_optional, require_buyer
from app.core.redis import get_redis
from app.core.request_utils import require_search_rate_limit
from app.models.buyer import BuyerProfile
from app.models.enums import ProductUnit, QualityGrade
from app.schemas.pagination import Page
from app.schemas.product import (
    ProductDetailRead,
    ProductListItem,
    ProductReportCreate,
    ProductReportRead,
    ProductSearchFilters,
    ProductSort,
    ProductSuggestion,
)
from app.services.product_search_service import ProductSearchService

router = APIRouter(prefix="/products", tags=["products"])


def get_search_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> ProductSearchService:
    return ProductSearchService(db, redis_client)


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
    "",
    response_model=Page[ProductListItem],
    summary="Public product list (filter + sort)",
    description=(
        "q, category_id, min/max_price, min/max_quantity, unit, city, district, "
        "delivery_available, pickup_available, min_farmer_rating, lat+lng(+radius_km), sort."
    ),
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
    "/search",
    response_model=Page[ProductListItem],
    summary="Full-text product search",
    description="Same filters as GET /products — this is a convenience alias emphasizing `q`.",
)
def search_products(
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
    summary="Search autocomplete suggestions",
    description="Up to `limit` product name candidates for a query prefix (spec §6).",
)
def search_suggestions(
    q: str = Query(..., min_length=1, max_length=100),
    limit: int = Query(8, ge=1, le=20),
    service: ProductSearchService = Depends(get_search_service),
    _rate_limit: None = Depends(require_search_rate_limit),
) -> list[ProductSuggestion]:
    return service.suggest(q, limit=limit)


@router.get(
    "/popular",
    response_model=list[ProductListItem],
    summary="Trending products (spec §71, §138)",
    description="Marketplace-wide, not personalized — see spec §73 for that. Cached.",
)
def popular_products(
    limit: int = Query(20, ge=1, le=50),
    service: ProductSearchService = Depends(get_search_service),
) -> list[ProductListItem]:
    return service.list_popular(limit=limit)


@router.get(
    "/{slug}",
    response_model=ProductDetailRead,
    summary="Product detail",
    description="Increments view_count. Farmer's phone/exact location are never included.",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_product_detail(
    slug: str, service: ProductSearchService = Depends(get_search_service)
) -> ProductDetailRead:
    return service.get_detail(slug)


@router.post(
    "/{product_id}/report",
    response_model=ProductReportRead,
    summary="Report a product (spec §32)",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def report_product(
    product_id: uuid.UUID,
    payload: ProductReportCreate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: ProductSearchService = Depends(get_search_service),
) -> ProductReportRead:
    return service.report(buyer.user, product_id, payload)


@router.get(
    "/{slug}/similar",
    response_model=list[ProductListItem],
    summary="Similar products",
    description="Same category, same farmer, similar price, or same city — no AI (spec §30).",
    responses={404: {"description": "PRODUCT_NOT_FOUND"}},
)
def get_similar_products(
    slug: str, service: ProductSearchService = Depends(get_search_service)
) -> list[ProductListItem]:
    return service.get_similar(slug)
