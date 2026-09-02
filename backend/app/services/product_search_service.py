"""Public marketplace: list/search/filter/sort, product detail (+ view
count), simple non-AI recommendations, and search suggestions/history
(Phase 6 spec §16-20, §30-31; Phase 12 spec §3-7).

Redis caching (spec §138-139): product detail, search suggestions, and
"popular products" are cached — the three read-heavy, change-slowly public
GETs. `search()` itself is deliberately NOT cached — filter/sort/page
combinations are too high-cardinality for a useful cache key. Invalidated
on price/stock/status change (`ProductService.update`/`_apply_quantity_
change`/`set_status` call `invalidate_product_cache`), not just left to
expire."""

import json
import uuid

import redis
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ProductNotFoundError
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    ProductModerationStatus,
    ProductStatus,
)
from app.models.product import Product
from app.models.product_report import ProductReport
from app.models.user import User
from app.repositories.product_report_repository import ProductReportRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.pagination import Page
from app.schemas.product import (
    CategorySummary,
    FarmerSummary,
    FarmSummary,
    ProductDetailRead,
    ProductImageRead,
    ProductListItem,
    ProductPriceTierRead,
    ProductReportCreate,
    ProductSearchFilters,
    ProductSort,
    ProductSuggestion,
    stock_display_for,
)
from app.services.analytics_event_service import AnalyticsEventService
from app.services.search_history_service import SearchHistoryService

_DETAIL_CACHE_PREFIX = "product:detail:v1:"
_SUGGEST_CACHE_PREFIX = "product:suggest:v1:"
_POPULAR_CACHE_KEY = "product:popular:v1"


def invalidate_product_cache(redis_client: redis.Redis | None, product_id: uuid.UUID) -> None:
    """Called wherever price/stock/status actually changes (spec §139) —
    a stale cached detail page would otherwise show a wrong price/stock
    for up to `product_detail_cache_ttl_seconds`."""
    if redis_client is None:
        return
    redis_client.delete(f"{_DETAIL_CACHE_PREFIX}{product_id}")
    redis_client.delete(_POPULAR_CACHE_KEY)


def _first_image_url(product: Product) -> str | None:
    if not product.images:
        return None
    primary = next((img for img in product.images if img.is_primary), None)
    return (primary or product.images[0]).image_url


def _to_list_item(product: Product, distance_km: float | None) -> ProductListItem:
    farmer = product.farmer
    return ProductListItem(
        id=product.id,
        name=product.name,
        slug=product.slug,
        price=float(product.price),
        currency=product.currency,
        unit=product.unit,
        available_quantity=float(product.available_quantity),
        minimum_order_quantity=float(product.minimum_order_quantity),
        delivery_available=product.delivery_available,
        pickup_available=product.pickup_available,
        image_url=_first_image_url(product),
        farmer=FarmerSummary(
            id=farmer.id,
            business_name=farmer.business_name,
            rating=float(farmer.rating),
            verification_status=farmer.verification_status,
        ),
        average_rating=(
            float(product.average_rating) if product.average_rating is not None else None
        ),
        review_count=product.review_count,
        distance_km=round(distance_km, 2) if distance_km is not None else None,
        quality_grade=product.quality_grade,
        stock_display=stock_display_for(product.status, float(product.available_quantity)),
        created_at=product.created_at,
    )


def _to_detail(product: Product) -> ProductDetailRead:
    farmer = product.farmer
    farm = product.farm
    address = farm.address if farm else None

    return ProductDetailRead(
        id=product.id,
        name=product.name,
        slug=product.slug,
        description=product.description,
        price=float(product.price),
        currency=product.currency,
        unit=product.unit,
        available_quantity=float(product.available_quantity),
        minimum_order_quantity=float(product.minimum_order_quantity),
        harvest_date=product.harvest_date,
        expiry_date=product.expiry_date,
        quality_grade=product.quality_grade,
        origin_region=product.origin_region,
        attributes=product.attributes,
        sku=product.sku,
        delivery_available=product.delivery_available,
        pickup_available=product.pickup_available,
        images=[ProductImageRead.model_validate(i) for i in product.images],
        price_tiers=[ProductPriceTierRead.model_validate(t) for t in product.price_tiers],
        stock_display=stock_display_for(product.status, float(product.available_quantity)),
        category=CategorySummary(
            id=product.category.id, name=product.category.name, slug=product.category.slug
        ),
        farmer=FarmerSummary(
            id=farmer.id,
            business_name=farmer.business_name,
            rating=float(farmer.rating),
            verification_status=farmer.verification_status,
        ),
        farm=(
            FarmSummary(
                id=farm.id,
                name=farm.name,
                city=address.city if address else None,
                district=address.district if address else None,
            )
            if farm
            else None
        ),
        rating=float(farmer.rating),
        average_rating=(
            float(product.average_rating) if product.average_rating is not None else None
        ),
        review_count=product.review_count,
        created_at=product.created_at,
    )


class ProductSearchService:
    def __init__(self, db: Session, redis_client: redis.Redis | None = None):
        self.db = db
        self.products = ProductRepository(db)
        self.search_history = SearchHistoryService(db)
        self.analytics = AnalyticsEventService(db)
        self.reports = ProductReportRepository(db)
        self.redis = redis_client

    def search(
        self,
        filters: ProductSearchFilters,
        *,
        page: int,
        page_size: int,
        buyer_id: uuid.UUID | None = None,
    ) -> Page[ProductListItem]:
        rows, total = self.products.search(filters, page=page, page_size=page_size)
        items = [_to_list_item(product, distance) for product, distance in rows]
        if buyer_id is not None and filters.q:
            self.search_history.record(buyer_id, filters.q, result_count=total)
        return Page.of(items, page=page, page_size=page_size, total=total)

    def suggest(self, q: str, *, limit: int) -> list[ProductSuggestion]:
        cache_key = f"{_SUGGEST_CACHE_PREFIX}{q.strip().lower()}:{limit}"
        if self.redis is not None:
            cached = self.redis.get(cache_key)
            if cached is not None:
                return [ProductSuggestion.model_validate(s) for s in json.loads(cached)]

        suggestions = [
            ProductSuggestion(id=p.id, name=p.name, slug=p.slug)
            for p in self.products.suggest(q, limit=limit)
        ]
        if self.redis is not None:
            self.redis.set(
                cache_key,
                json.dumps([s.model_dump(mode="json") for s in suggestions]),
                ex=get_settings().search_suggestions_cache_ttl_seconds,
            )
        return suggestions

    def _cached_detail(self, cache_key: str) -> ProductDetailRead | None:
        if self.redis is None:
            return None
        cached = self.redis.get(cache_key)
        return ProductDetailRead.model_validate_json(cached) if cached is not None else None

    def _store_detail_cache(self, cache_key: str, detail: ProductDetailRead) -> None:
        if self.redis is not None:
            self.redis.set(
                cache_key,
                detail.model_dump_json(),
                ex=get_settings().product_detail_cache_ttl_seconds,
            )

    def get_detail(self, slug: str) -> ProductDetailRead:
        product = self.products.get_by_slug(slug)
        if (
            product is None
            or product.status != ProductStatus.ACTIVE
            or product.moderation_status != ProductModerationStatus.APPROVED
        ):
            raise ProductNotFoundError("Product not found")

        self._track_view(product.id)
        self.products.increment_view_count(product.id)

        cache_key = f"{_DETAIL_CACHE_PREFIX}{product.id}"
        cached = self._cached_detail(cache_key)
        if cached is not None:
            return cached
        detail = _to_detail(product)
        self._store_detail_cache(cache_key, detail)
        return detail

    def get_detail_by_id(self, product_id: uuid.UUID) -> ProductDetailRead:
        """Same as `get_detail`, keyed by id rather than slug — backs
        `GET /marketplace/products/{id}` (spec §54), which is id-based unlike
        the slug-based `/products/{slug}`."""
        cache_key = f"{_DETAIL_CACHE_PREFIX}{product_id}"
        cached = self._cached_detail(cache_key)

        product = self.products.get(product_id)
        if (
            product is None
            or product.status != ProductStatus.ACTIVE
            or product.moderation_status != ProductModerationStatus.APPROVED
        ):
            raise ProductNotFoundError("Product not found")

        self._track_view(product.id)
        self.products.increment_view_count(product.id)

        if cached is not None:
            return cached
        detail = _to_detail(product)
        self._store_detail_cache(cache_key, detail)
        return detail

    def list_popular(self, *, limit: int = 20) -> list[ProductListItem]:
        """Spec §138 — "popular products" cache: the canonical no-filter,
        POPULAR-sorted first page. Not personalized (see spec §73 for
        that), just the marketplace-wide trending list."""
        if self.redis is not None:
            cached = self.redis.get(_POPULAR_CACHE_KEY)
            if cached is not None:
                return [ProductListItem.model_validate(p) for p in json.loads(cached)]

        filters = ProductSearchFilters(sort=ProductSort.POPULAR)
        rows, _total = self.products.search(filters, page=1, page_size=limit)
        items = [_to_list_item(product, distance) for product, distance in rows]
        if self.redis is not None:
            self.redis.set(
                _POPULAR_CACHE_KEY,
                json.dumps([i.model_dump(mode="json") for i in items]),
                ex=get_settings().popular_products_cache_ttl_seconds,
            )
        return items

    def _track_view(self, product_id: uuid.UUID) -> None:
        # Actor is deliberately unattributed (SYSTEM) — a product-detail
        # view is anonymous/unauthenticated as often as not, and the event
        # only needs entity_id for per-product daily view aggregation
        # (spec §18-20), not who viewed it.
        self.analytics.track(
            AnalyticsEventType.PRODUCT_VIEWED,
            actor_type=AnalyticsActorType.SYSTEM,
            entity_type=AnalyticsEntityType.PRODUCT,
            entity_id=product_id,
        )

    def report(
        self, reporter: User, product_id: uuid.UUID, payload: ProductReportCreate
    ) -> ProductReport:
        """Spec §32 — a product can be reported before any order exists
        against it, so this only checks the product exists, not ownership
        of a completed order (unlike ProductReviewService)."""
        product = self.products.get(product_id)
        if product is None:
            raise ProductNotFoundError("Product not found")
        report = ProductReport(
            product_id=product.id,
            reporter_id=reporter.id,
            reason=payload.reason,
            note=payload.note,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        return report

    def get_similar(self, slug: str, *, limit: int = 6) -> list[ProductListItem]:
        product = self.products.get_by_slug(slug)
        if product is None:
            raise ProductNotFoundError("Product not found")
        return [_to_list_item(p, None) for p in self.products.list_similar(product, limit=limit)]
