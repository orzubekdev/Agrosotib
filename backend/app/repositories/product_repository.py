import uuid
from datetime import UTC, datetime, timedelta

from geoalchemy2.elements import WKTElement
from sqlalchemy import Float, case, cast, func, null, or_, select, update

from app.models.address import Address
from app.models.enums import ProductModerationStatus, ProductStatus
from app.models.farmer import Farm, SellerProfile
from app.models.product import Product, ProductCategory
from app.repositories.base import BaseRepository
from app.schemas.product import ProductSearchFilters, ProductSort
from app.utils.uzbek_transliteration import transliterated_variant


def _query_variants(q: str) -> list[str]:
    """Search normalization (spec §21) — the query as typed, plus its
    cross-script transliteration if one exists, so "pomidor" and
    "помидор" both match a product stored in either script."""
    variants = [q]
    alt = transliterated_variant(q)
    if alt:
        variants.append(alt)
    return variants


class ProductRepository(BaseRepository[Product]):
    model = Product

    def get_by_slug(self, slug: str) -> Product | None:
        return self.db.scalars(select(Product).where(Product.slug == slug)).first()

    def list_admin_paginated(
        self,
        *,
        moderation_status: ProductModerationStatus | None = None,
        status: ProductStatus | None = None,
        search: str | None = None,
        page: int,
        page_size: int,
    ) -> tuple[list[Product], int]:
        """Admin product moderation queue (spec §16)."""
        stmt = select(Product)
        if moderation_status is not None:
            stmt = stmt.where(Product.moderation_status == moderation_status)
        if status is not None:
            stmt = stmt.where(Product.status == status)
        if search:
            stmt = stmt.where(Product.name.ilike(f"%{search}%"))

        total = self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = list(
            self.db.scalars(
                stmt.order_by(Product.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def slug_exists(self, slug: str) -> bool:
        return self.db.scalar(select(Product.id).where(Product.slug == slug)) is not None

    def sku_exists(self, sku: str) -> bool:
        return self.db.scalar(select(Product.id).where(Product.sku == sku)) is not None

    def name_exists_for_farmer(self, farmer_id: uuid.UUID, name: str) -> bool:
        """Spec §65 — soft duplicate-detection for bulk import: an exact,
        case-insensitive name match against this farmer's own catalog."""
        return (
            self.db.scalar(
                select(Product.id).where(
                    Product.farmer_id == farmer_id, func.lower(Product.name) == name.lower()
                )
            )
            is not None
        )

    def get_owned(self, product_id: uuid.UUID, farmer_id: uuid.UUID) -> Product | None:
        return self.db.scalars(
            select(Product).where(Product.id == product_id, Product.farmer_id == farmer_id)
        ).first()

    def lock_for_checkout(self, product_ids: list[uuid.UUID]) -> list[Product]:
        """SELECT ... FOR UPDATE on every product in a checkout, in a fixed
        (sorted-by-id) order — that fixed order is what prevents deadlocks
        when two concurrent checkouts both touch an overlapping set of
        products (Phase 7 spec §7). Holds the lock until the caller commits
        or rolls back.

        `populate_existing=True` is required, not cosmetic: the cart view
        (CartItemRepository.list_by_cart) may have already loaded these same
        Product rows into this session's identity map *before* the lock was
        taken. Without it, SQLAlchemy would short-circuit and hand back the
        pre-lock (possibly stale) Python objects instead of refreshing them
        from the just-locked, latest-committed row."""
        if not product_ids:
            return []
        stmt = (
            select(Product)
            .where(Product.id.in_(product_ids))
            .order_by(Product.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list(self.db.scalars(stmt))

    def list_by_farmer(self, farmer_id: uuid.UUID) -> list[Product]:
        return list(self.db.scalars(select(Product).where(Product.farmer_id == farmer_id)))

    def list_active(self) -> list[Product]:
        return list(
            self.db.scalars(
                select(Product).where(
                    Product.status == ProductStatus.ACTIVE,
                    Product.moderation_status == ProductModerationStatus.APPROVED,
                )
            )
        )

    def count_by_farmer(self, farmer_id: uuid.UUID, *, status: ProductStatus | None = None) -> int:
        stmt = select(func.count()).select_from(Product).where(Product.farmer_id == farmer_id)
        if status is not None:
            stmt = stmt.where(Product.status == status)
        return self.db.scalar(stmt) or 0

    def count_by_farm(self, farm_id: uuid.UUID) -> int:
        """Used by FarmService to decide hard-delete vs soft-delete (Phase 4 spec §23)."""
        return (
            self.db.scalar(
                select(func.count()).select_from(Product).where(Product.farm_id == farm_id)
            )
            or 0
        )

    def list_by_farmer_paginated(
        self,
        farmer_id: uuid.UUID,
        *,
        status: ProductStatus | None = None,
        category_id: uuid.UUID | None = None,
        sort: str = "newest",
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Product], int]:
        """Farmer's own product list (Phase 6 spec §21) — every status is
        visible here, unlike the public marketplace."""
        base = select(Product).where(Product.farmer_id == farmer_id)
        if status is not None:
            base = base.where(Product.status == status)
        if category_id is not None:
            base = base.where(Product.category_id == category_id)

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0

        order = {
            "oldest": Product.created_at.asc(),
            "price": Product.price.asc(),
            "quantity": Product.available_quantity.desc(),
        }.get(sort, Product.created_at.desc())

        items = list(
            self.db.scalars(base.order_by(order).offset((page - 1) * page_size).limit(page_size))
        )
        return items, total

    def increment_view_count(self, product_id: uuid.UUID) -> None:
        """A single atomic UPDATE — safe under concurrent requests without
        needing a SELECT-then-UPDATE round trip (Phase 6 spec §31)."""
        self.db.execute(
            update(Product)
            .where(Product.id == product_id)
            .values(view_count=Product.view_count + 1)
        )
        self.db.commit()

    def list_similar(self, product: Product, *, limit: int = 6) -> list[Product]:
        """Same category, same farmer, similar price (±20%), or same city —
        no AI, per spec §30."""
        price = float(product.price)
        conditions = [
            Product.category_id == product.category_id,
            Product.farmer_id == product.farmer_id,
            Product.price.between(price * 0.8, price * 1.2),
        ]

        city = product.farm.address.city if product.farm and product.farm.address else None
        if city:
            same_city_farms = (
                select(Farm.id)
                .join(Address, Farm.address_id == Address.id)
                .where(Address.city == city)
            )
            conditions.append(Product.farm_id.in_(same_city_farms))

        stmt = (
            select(Product)
            .where(
                Product.id != product.id,
                Product.status == ProductStatus.ACTIVE,
                Product.moderation_status == ProductModerationStatus.APPROVED,
            )
            .where(or_(*conditions))
            .order_by(Product.created_at.desc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))

    def search(
        self, filters: ProductSearchFilters, *, page: int, page_size: int
    ) -> tuple[list[tuple[Product, float | None]], int]:
        """Public marketplace list/search — see ProductSearchService for the
        higher-level orchestration. Always joins farmer/category (required
        columns, cheap) and left-joins farm/address (nullable, still 1:1 so
        it never multiplies rows — safe to count/paginate directly)."""
        base = (
            select(Product)
            .join(SellerProfile, Product.farmer_id == SellerProfile.id)
            .join(ProductCategory, Product.category_id == ProductCategory.id)
            .outerjoin(Farm, Product.farm_id == Farm.id)
            .outerjoin(Address, Farm.address_id == Address.id)
            .where(
                Product.status == ProductStatus.ACTIVE,
                Product.moderation_status == ProductModerationStatus.APPROVED,
            )
        )

        if filters.q:
            q_variants = _query_variants(filters.q)
            match_conditions = []
            for variant in q_variants:
                tsquery = func.plainto_tsquery("simple", variant)
                match_conditions.append(Product.search_vector.op("@@")(tsquery))
                match_conditions.append(ProductCategory.name.ilike(f"%{variant}%"))
            base = base.where(or_(*match_conditions))
        if filters.category_id is not None:
            base = base.where(Product.category_id == filters.category_id)
        if filters.farmer_id is not None:
            base = base.where(Product.farmer_id == filters.farmer_id)
        if filters.min_price is not None:
            base = base.where(Product.price >= filters.min_price)
        if filters.max_price is not None:
            base = base.where(Product.price <= filters.max_price)
        if filters.min_quantity is not None:
            base = base.where(Product.available_quantity >= filters.min_quantity)
        if filters.max_quantity is not None:
            base = base.where(Product.available_quantity <= filters.max_quantity)
        if filters.unit is not None:
            base = base.where(Product.unit == filters.unit)
        if filters.city:
            base = base.where(Address.city.ilike(f"%{filters.city}%"))
        if filters.district:
            base = base.where(Address.district.ilike(f"%{filters.district}%"))
        if filters.delivery_available is not None:
            base = base.where(Product.delivery_available == filters.delivery_available)
        if filters.pickup_available is not None:
            base = base.where(Product.pickup_available == filters.pickup_available)
        if filters.min_farmer_rating is not None:
            base = base.where(SellerProfile.rating >= filters.min_farmer_rating)
        if filters.quality_grade is not None:
            base = base.where(Product.quality_grade == filters.quality_grade)
        if filters.harvest_within_days is not None:
            cutoff = (datetime.now(UTC) - timedelta(days=filters.harvest_within_days)).date()
            base = base.where(Product.harvest_date.is_not(None), Product.harvest_date >= cutoff)

        point = None
        if filters.lat is not None and filters.lng is not None:
            point = WKTElement(f"POINT({filters.lng} {filters.lat})", srid=4326)
            if filters.radius_km is not None:
                base = base.where(Farm.location.is_not(None))
                base = base.where(func.ST_DWithin(Farm.location, point, filters.radius_km * 1000))

        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0

        distance_col = (
            (func.ST_Distance(Farm.location, point) / 1000.0)
            if point is not None
            else cast(null(), Float)
        )
        data_stmt = base.add_columns(distance_col.label("distance_km"))

        if filters.sort == ProductSort.PRICE_ASC:
            data_stmt = data_stmt.order_by(Product.price.asc())
        elif filters.sort == ProductSort.PRICE_DESC:
            data_stmt = data_stmt.order_by(Product.price.desc())
        elif filters.sort == ProductSort.RATING:
            data_stmt = data_stmt.order_by(SellerProfile.rating.desc())
        elif filters.sort == ProductSort.POPULAR:
            data_stmt = data_stmt.order_by(Product.view_count.desc())
        elif filters.sort == ProductSort.DISTANCE and point is not None:
            data_stmt = data_stmt.order_by(distance_col.asc())
        elif filters.q and filters.sort in (ProductSort.NEWEST, ProductSort.BEST_MATCH):
            # Relevance ranking (spec §5, §69-70) — the caller left `sort`
            # at its default (or asked for BEST_MATCH explicitly) while
            # searching, so rank by match quality instead of pure recency:
            # exact name match, then name-starts-with, then name-contains,
            # then category match, then description-only (ts_rank as the
            # tiebreaker within each tier). Both query variants (spec §21
            # normalization) are checked at every tier.
            q_variants = _query_variants(filters.q)
            priority_cases = []
            for variant in q_variants:
                v_lower = variant.lower()
                priority_cases.append((func.lower(Product.name) == v_lower, 0))
                priority_cases.append((Product.name.ilike(f"{variant}%"), 1))
                priority_cases.append((Product.name.ilike(f"%{variant}%"), 2))
                priority_cases.append((ProductCategory.name.ilike(f"%{variant}%"), 3))
            priority = case(*priority_cases, else_=4)
            best_rank = func.greatest(
                *(
                    func.ts_rank(Product.search_vector, func.plainto_tsquery("simple", variant))
                    for variant in q_variants
                )
            )
            data_stmt = data_stmt.order_by(
                priority.asc(),
                best_rank.desc(),
                Product.created_at.desc(),
            )
        else:
            data_stmt = data_stmt.order_by(Product.created_at.desc())

        data_stmt = data_stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self.db.execute(data_stmt).all()
        return [(row[0], row[1]) for row in rows], total

    def suggest(self, q: str, *, limit: int = 8) -> list[Product]:
        """Autocomplete candidates for `GET /marketplace/search/suggestions`
        (spec §6) — prefix matches ranked ahead of contains-matches, active/
        approved products only, distinct names only (an exact `1-nav`/
        `cherry` style duplicate isn't useful twice in a dropdown). Tries
        both script variants (spec §21) same as `search()`."""
        q_variants = _query_variants(q)
        priority_cases = [(Product.name.ilike(f"{v}%"), 0) for v in q_variants]
        priority = case(*priority_cases, else_=1)
        contains_conditions = [Product.name.ilike(f"%{v}%") for v in q_variants]
        stmt = (
            select(Product)
            .where(
                Product.status == ProductStatus.ACTIVE,
                Product.moderation_status == ProductModerationStatus.APPROVED,
                or_(*contains_conditions),
            )
            .order_by(priority.asc(), Product.view_count.desc(), Product.name.asc())
            .limit(limit)
        )
        return list(self.db.scalars(stmt))
