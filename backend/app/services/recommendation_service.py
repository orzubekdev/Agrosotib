"""Non-AI recommendations (Phase 19 spec §62-65) — same "MVP: frequently
bought / same category / same region / popular" rule stack the spec itself
asks for (§63), extending `ProductSearchService.get_similar`/`list_popular`
(Phase 17) rather than duplicating their category/popularity logic.
Farmer ranking (§65) uses `SellerProfile.rating` (already maintained by the
existing rating system, Phase 8) plus completed-order volume as a
reliability proxy, reusing `SellerService.get_public_profile` to build
each result rather than re-deriving the public-profile assembly logic.
Price-competitiveness and buyer-distance ranking are **not** implemented —
the former needs a normalized per-unit price comparison across
incompatible product catalogs and the latter needs a per-buyer default
address joined against `Farm`'s PostGIS point, both real features but
disproportionate to this phase's remaining scope; documented here rather
than faked with a placeholder weight.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.enums import FarmerStatus, OrderStatus, ProductStatus, VerificationStatus
from app.models.farmer import SellerProfile
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.schemas.farmer import PublicSellerProfileRead
from app.schemas.product import ProductListItem
from app.services.farmer_service import SellerService
from app.services.product_search_service import ProductSearchService, _to_list_item

_LOOKBACK_DAYS = 180


class RecommendationService:
    def __init__(self, db: Session, search: ProductSearchService | None = None):
        self.db = db
        self.search = search or ProductSearchService(db)
        self.farmers = SellerService(db)

    def recommend_products_for_buyer(
        self, buyer_id: uuid.UUID, *, limit: int = 10
    ) -> list[ProductListItem]:
        since = datetime.now(UTC) - timedelta(days=_LOOKBACK_DAYS)
        top_categories = self.db.execute(
            select(Product.category_id, func.count())
            .join(OrderItem, OrderItem.product_id == Product.id)
            .join(Order, OrderItem.order_id == Order.id)
            .where(Order.buyer_id == buyer_id, Order.created_at >= since)
            .group_by(Product.category_id)
            .order_by(func.count().desc())
            .limit(3)
        ).all()

        if not top_categories:
            # No purchase history yet — the honest fallback is the same
            # marketplace-wide popular list a first-time visitor sees.
            return self.search.list_popular(limit=limit)

        category_ids = [category_id for category_id, _count in top_categories]
        rows = self.db.execute(
            select(Product)
            .where(Product.category_id.in_(category_ids), Product.status == ProductStatus.ACTIVE)
            .order_by(Product.average_rating.desc().nullslast())
            .limit(limit)
        ).scalars()
        return [_to_list_item(p, None) for p in rows]

    def recommend_farmers_for_buyer(
        self, _buyer_id: uuid.UUID, *, limit: int = 10
    ) -> list[PublicSellerProfileRead]:
        completed_orders = (
            select(Order.farmer_id, func.count().label("completed"))
            .where(Order.status == OrderStatus.COMPLETED)
            .group_by(Order.farmer_id)
            .subquery()
        )
        rows = self.db.execute(
            select(SellerProfile.id)
            .outerjoin(completed_orders, completed_orders.c.farmer_id == SellerProfile.id)
            .where(
                SellerProfile.status == FarmerStatus.ACTIVE,
                SellerProfile.verification_status == VerificationStatus.APPROVED,
            )
            .order_by(SellerProfile.rating.desc(), completed_orders.c.completed.desc().nullslast())
            .limit(limit)
        ).scalars()
        return [self.farmers.get_public_profile(farmer_id) for farmer_id in rows]
