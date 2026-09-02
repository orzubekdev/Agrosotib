"""Farmer's own product CRUD.

Business rule (Phase 6 spec §5): only an APPROVED+ACTIVE farmer's product can
actually be ACTIVE — everyone else's create/update/status request is silently
downgraded to DRAFT, and a SUSPENDED farmer can't create at all.
"""

import uuid

import redis
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    CategoryNotFoundError,
    FarmNotFoundError,
    ForbiddenError,
    ProductNotFoundError,
    RejectionReasonRequiredError,
    SellerSuspendedError,
)
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    FarmerStatus,
    InventoryTransactionType,
    ProductModerationStatus,
    ProductStatus,
    VerificationStatus,
)
from app.models.farmer import SellerProfile
from app.models.product import Product
from app.models.product_price_history import ProductPriceHistory
from app.repositories.category_repository import CategoryRepository
from app.repositories.farm_repository import FarmRepository
from app.repositories.order_repository import OrderItemRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.product import (
    ProductCreate,
    ProductModerationUpdate,
    ProductStatusUpdate,
    ProductUpdate,
)
from app.services.analytics_event_service import AnalyticsEventService
from app.services.inventory_transaction_service import log_inventory_transaction
from app.services.product_search_service import invalidate_product_cache
from app.services.sku_service import generate_sku
from app.services.stock_alert_service import StockAlertService
from app.utils.slugify import unique_slug


class ProductService:
    def __init__(self, db: Session, redis_client: redis.Redis | None = None):
        self.db = db
        self.products = ProductRepository(db)
        self.categories = CategoryRepository(db)
        self.farms = FarmRepository(db)
        self.order_items = OrderItemRepository(db)
        self.stock_alerts = StockAlertService(db)
        self.analytics = AnalyticsEventService(db)
        self.redis = redis_client

    def _farmer_can_publish(self, farmer: SellerProfile) -> bool:
        return (
            farmer.verification_status == VerificationStatus.APPROVED
            and farmer.status == FarmerStatus.ACTIVE
        )

    def _resolve_status(self, farmer: SellerProfile, requested: ProductStatus) -> ProductStatus:
        if requested == ProductStatus.ACTIVE and not self._farmer_can_publish(farmer):
            return ProductStatus.DRAFT
        return requested

    def _validate_category(self, category_id: uuid.UUID) -> None:
        if self.categories.get(category_id) is None:
            raise CategoryNotFoundError("Category not found")

    def _validate_farm(self, farmer: SellerProfile, farm_id: uuid.UUID | None) -> None:
        if farm_id is None:
            return
        farm = self.farms.get(farm_id)
        if farm is None or not farm.is_active:
            raise FarmNotFoundError("Farm not found")
        if farm.farmer_id != farmer.id:
            raise ForbiddenError("You do not have access to this farm")

    def _default_origin_region(
        self, farmer: SellerProfile, farm_id: uuid.UUID | None
    ) -> str | None:
        """Spec §24 — defaults from the farm's own address city, editable
        independently afterward. Falls back to the farmer's first farm with
        an address if no specific farm was picked for this product."""
        farm = self.farms.get(farm_id) if farm_id else self.farms.get_first_with_address(farmer.id)
        if farm is not None and farm.address is not None:
            return farm.address.city
        return None

    def create(self, farmer: SellerProfile, payload: ProductCreate) -> Product:
        if farmer.status == FarmerStatus.SUSPENDED:
            raise SellerSuspendedError("Farmer account is suspended")

        self._validate_category(payload.category_id)
        self._validate_farm(farmer, payload.farm_id)

        origin_region = payload.origin_region or self._default_origin_region(
            farmer, payload.farm_id
        )
        sku = generate_sku(
            self.products, name=payload.name, region=origin_region, settings=get_settings()
        )

        product = Product(
            farmer_id=farmer.id,
            seller_id=farmer.id,
            farm_id=payload.farm_id,
            category_id=payload.category_id,
            name=payload.name,
            slug=unique_slug(payload.name, slug_exists=self.products.slug_exists),
            description=payload.description,
            price=payload.price,
            currency=payload.currency,
            unit=payload.unit,
            available_quantity=payload.available_quantity,
            minimum_order_quantity=payload.minimum_order_quantity,
            harvest_date=payload.harvest_date,
            expiry_date=payload.expiry_date,
            quality_grade=payload.quality_grade,
            origin_region=origin_region,
            attributes=payload.attributes,
            sku=sku,
            delivery_available=payload.delivery_available,
            pickup_available=payload.pickup_available,
            status=self._resolve_status(farmer, payload.status),
        )
        self.products.create(product)
        if float(payload.available_quantity) > 0:
            log_inventory_transaction(
                self.db,
                product_id=product.id,
                type=InventoryTransactionType.RESTOCK,
                quantity=float(payload.available_quantity),
            )
        self.analytics.track(
            AnalyticsEventType.PRODUCT_CREATED,
            actor_type=AnalyticsActorType.FARMER,
            entity_type=AnalyticsEntityType.PRODUCT,
            user_id=farmer.user_id,
            entity_id=product.id,
        )
        self.db.commit()
        return product

    def _get_owned(self, farmer: SellerProfile, product_id: uuid.UUID) -> Product:
        product = self.products.get(product_id)
        if product is None:
            raise ProductNotFoundError("Product not found")
        if product.farmer_id != farmer.id:
            raise ForbiddenError("You do not have access to this product")
        return product

    def get(self, farmer: SellerProfile, product_id: uuid.UUID) -> Product:
        return self._get_owned(farmer, product_id)

    def list_for_farmer(
        self,
        farmer: SellerProfile,
        *,
        status: ProductStatus | None,
        category_id: uuid.UUID | None,
        sort: str,
        page: int,
        page_size: int,
    ) -> tuple[list[Product], int]:
        return self.products.list_by_farmer_paginated(
            farmer.id,
            status=status,
            category_id=category_id,
            sort=sort,
            page=page,
            page_size=page_size,
        )

    def _apply_quantity_change(
        self, farmer: SellerProfile, product: Product, new_quantity: float
    ) -> None:
        old_quantity = float(product.available_quantity)
        was_out_of_stock = product.status == ProductStatus.OUT_OF_STOCK
        product.available_quantity = new_quantity
        if new_quantity == 0 and product.status == ProductStatus.ACTIVE:
            product.status = ProductStatus.OUT_OF_STOCK
            self.stock_alerts.reset_notified_on_out_of_stock(product.id)
        elif new_quantity > 0 and was_out_of_stock:
            product.status = self._resolve_status(farmer, ProductStatus.ACTIVE)
            if product.status == ProductStatus.ACTIVE:
                self.stock_alerts.notify_back_in_stock(product.id, product.name)

        delta = new_quantity - old_quantity
        if delta != 0:
            log_inventory_transaction(
                self.db,
                product_id=product.id,
                type=(
                    InventoryTransactionType.RESTOCK
                    if delta > 0
                    else InventoryTransactionType.ADJUSTMENT
                ),
                quantity=delta,
            )

    def update(
        self, farmer: SellerProfile, product_id: uuid.UUID, payload: ProductUpdate
    ) -> Product:
        product = self._get_owned(farmer, product_id)

        if payload.category_id is not None:
            self._validate_category(payload.category_id)
            product.category_id = payload.category_id
        if payload.farm_id is not None:
            self._validate_farm(farmer, payload.farm_id)
            product.farm_id = payload.farm_id
        if payload.name is not None:
            product.name = payload.name
        if payload.description is not None:
            product.description = payload.description
        if payload.price is not None and float(payload.price) != float(product.price):
            self.db.add(
                ProductPriceHistory(
                    product_id=product.id,
                    old_price=product.price,
                    new_price=payload.price,
                    changed_by=farmer.user_id,
                )
            )
            product.price = payload.price
        if payload.unit is not None:
            product.unit = payload.unit
        if payload.minimum_order_quantity is not None:
            product.minimum_order_quantity = payload.minimum_order_quantity
        if payload.harvest_date is not None:
            product.harvest_date = payload.harvest_date
        if payload.expiry_date is not None:
            product.expiry_date = payload.expiry_date
        if payload.quality_grade is not None:
            product.quality_grade = payload.quality_grade
        if payload.origin_region is not None:
            product.origin_region = payload.origin_region
        if payload.attributes is not None:
            product.attributes = payload.attributes
        if payload.delivery_available is not None:
            product.delivery_available = payload.delivery_available
        if payload.pickup_available is not None:
            product.pickup_available = payload.pickup_available
        if payload.available_quantity is not None:
            self._apply_quantity_change(farmer, product, payload.available_quantity)

        self.analytics.track(
            AnalyticsEventType.PRODUCT_UPDATED,
            actor_type=AnalyticsActorType.FARMER,
            entity_type=AnalyticsEntityType.PRODUCT,
            user_id=farmer.user_id,
            entity_id=product.id,
        )
        self.db.commit()
        invalidate_product_cache(self.redis, product.id)
        return product

    def set_status(
        self, farmer: SellerProfile, product_id: uuid.UUID, payload: ProductStatusUpdate
    ) -> Product:
        product = self._get_owned(farmer, product_id)
        product.status = self._resolve_status(farmer, payload.status)
        self.db.commit()
        invalidate_product_cache(self.redis, product.id)
        return product

    def delete(self, farmer: SellerProfile, product_id: uuid.UUID) -> bool:
        """True = hard-deleted. False = deactivated (order history exists —
        Phase 6 spec §23, mirrors FarmService.delete from Phase 4)."""
        product = self._get_owned(farmer, product_id)

        if self.order_items.count_by_product(product.id) > 0:
            product.status = ProductStatus.INACTIVE
            self.db.commit()
            return False

        self.products.delete(product)
        self.db.commit()
        return True

    # -- admin --------------------------------------------------------------

    def admin_get(self, product_id: uuid.UUID) -> Product:
        product = self.products.get(product_id)
        if product is None:
            raise ProductNotFoundError("Product not found")
        return product

    def admin_list(
        self,
        *,
        moderation_status: ProductModerationStatus | None,
        status: ProductStatus | None,
        search: str | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Product], int]:
        return self.products.list_admin_paginated(
            moderation_status=moderation_status,
            status=status,
            search=search,
            page=page,
            page_size=page_size,
        )

    def admin_moderate(self, product_id: uuid.UUID, payload: ProductModerationUpdate) -> Product:
        """Phase 11 spec §16-17, extended Phase 19 spec §17-18. Any status
        other than APPROVED drops the product out of every public
        marketplace query immediately — see the `moderation_status ==
        APPROVED` filter added to `ProductRepository.list_active`/
        `search`/`list_similar`. A rejection reason is now required (not
        just accepted) for REJECTED/SUSPENDED/ARCHIVED — spec §18's own
        wording ("reason kiritishi shart") was never enforced before this
        phase, only stored when the caller happened to supply one."""
        product = self.admin_get(product_id)
        rejectable = (
            ProductModerationStatus.REJECTED,
            ProductModerationStatus.SUSPENDED,
            ProductModerationStatus.ARCHIVED,
        )
        if payload.status in rejectable and payload.rejection_reason is None:
            raise RejectionReasonRequiredError(
                f"A rejection_reason is required when setting status to {payload.status}"
            )
        product.moderation_status = payload.status
        product.rejection_reason = (
            payload.rejection_reason if payload.status in rejectable else None
        )
        self.db.commit()
        invalidate_product_cache(self.redis, product.id)
        return product
