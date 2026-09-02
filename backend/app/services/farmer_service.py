"""Farmer's own profile/dashboard, the buyer-facing public profile, and admin
farmer management (list/detail/verification/status)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import SellerNotFoundError
from app.models.admin_action import AdminAction
from app.models.enums import (
    AnalyticsActorType,
    AnalyticsEntityType,
    AnalyticsEventType,
    OrderStatus,
    ProductStatus,
    VerificationStatus,
)
from app.models.farmer import SellerProfile
from app.models.user import User
from app.repositories.farm_repository import FarmRepository
from app.repositories.farmer_repository import SellerProfileRepository
from app.repositories.order_repository import OrderRepository
from app.repositories.payment_repository import TransactionRepository
from app.repositories.product_repository import ProductRepository
from app.schemas.farmer import (
    PublicSellerProfileRead,
    SellerAccountStatusUpdate,
    SellerDashboardResponse,
    SellerListFilters,
    SellerProfileUpdate,
    SellerVerificationUpdate,
)
from app.services.analytics_event_service import AnalyticsEventService

_PROFILE_COMPLETION_CHECKS = 4  # business_name, description, has_farm, has_address


class SellerService:
    def __init__(self, db: Session):
        self.db = db
        self.farmers = SellerProfileRepository(db)
        self.farms = FarmRepository(db)
        self.products = ProductRepository(db)
        self.orders = OrderRepository(db)
        self.transactions = TransactionRepository(db)
        self.analytics = AnalyticsEventService(db)

    def update_profile(self, farmer: SellerProfile, payload: SellerProfileUpdate) -> SellerProfile:
        if payload.business_name is not None:
            farmer.business_name = payload.business_name
        if payload.description is not None:
            farmer.description = payload.description
        self.db.commit()
        return farmer

    def _profile_completion_percentage(self, farmer: SellerProfile) -> int:
        farms = self.farms.list_by_farmer(farmer.id)
        checks = [
            bool(farmer.business_name and farmer.business_name.strip()),
            bool(farmer.description and farmer.description.strip()),
            len(farms) > 0,
            any(f.address_id is not None for f in farms),
        ]
        assert len(checks) == _PROFILE_COMPLETION_CHECKS
        return round(100 * sum(checks) / len(checks))

    def get_dashboard(self, farmer: SellerProfile) -> SellerDashboardResponse:
        total_sales = self.orders.sum_subtotal_by_farmer(farmer.id, status=OrderStatus.COMPLETED)
        current_balance = self.transactions.balance_for_user(farmer.user_id)

        return SellerDashboardResponse(
            total_products=self.products.count_by_farmer(farmer.id),
            active_products=self.products.count_by_farmer(farmer.id, status=ProductStatus.ACTIVE),
            total_orders=self.orders.count_by_farmer(farmer.id),
            pending_orders=self.orders.count_pending_by_farmer(farmer.id),
            completed_orders=self.orders.count_by_farmer(farmer.id, status=OrderStatus.COMPLETED),
            total_sales=float(total_sales),
            current_balance=float(current_balance),
            rating=float(farmer.rating),
            profile_completion_percentage=self._profile_completion_percentage(farmer),
        )

    def get_public_profile(self, farmer_id: uuid.UUID) -> PublicSellerProfileRead:
        farmer = self.farmers.get(farmer_id)
        if farmer is None:
            raise SellerNotFoundError("Farmer not found")

        representative_farm = self.farms.get_first_with_address(farmer.id)
        address = representative_farm.address if representative_farm else None

        return PublicSellerProfileRead(
            id=farmer.id,
            business_name=farmer.business_name,
            description=farmer.description,
            rating=float(farmer.rating),
            total_sales=float(farmer.total_sales),
            total_products=self.products.count_by_farmer(farmer.id, status=ProductStatus.ACTIVE),
            total_completed_orders=self.orders.count_by_farmer(
                farmer.id, status=OrderStatus.COMPLETED
            ),
            verification_status=farmer.verification_status,
            city=address.city if address else None,
            district=address.district if address else None,
            created_at=farmer.created_at,
        )

    # --- Admin ---------------------------------------------------------

    def admin_list(
        self, filters: SellerListFilters, *, page: int, page_size: int
    ) -> tuple[list[SellerProfile], dict[uuid.UUID, int], int]:
        items, total = self.farmers.list_paginated(
            verification_status=filters.verification_status,
            status=filters.status,
            min_rating=filters.min_rating,
            created_after=filters.created_after,
            created_before=filters.created_before,
            search=filters.search,
            page=page,
            page_size=page_size,
        )
        farm_counts = self.farms.counts_by_farmer_ids([f.id for f in items])
        return items, farm_counts, total

    def admin_get(self, farmer_id: uuid.UUID) -> SellerProfile:
        farmer = self.farmers.get(farmer_id)
        if farmer is None:
            raise SellerNotFoundError("Farmer not found")
        return farmer

    def farms_count(self, farmer_id: uuid.UUID) -> int:
        return self.farms.count_by_farmer(farmer_id)

    def admin_set_verification(
        self, admin_user: User, farmer_id: uuid.UUID, payload: SellerVerificationUpdate
    ) -> SellerProfile:
        farmer = self.admin_get(farmer_id)
        farmer.verification_status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"FARMER_VERIFICATION_{payload.status.value}",
                entity_type="farmer_profile",
                entity_id=farmer.id,
                description=payload.note,
            )
        )
        if payload.status == VerificationStatus.APPROVED:
            self.analytics.track(
                AnalyticsEventType.USER_VERIFIED,
                actor_type=AnalyticsActorType.ADMIN,
                entity_type=AnalyticsEntityType.FARMER,
                user_id=farmer.user_id,
                entity_id=farmer.id,
            )
        self.db.commit()
        return farmer

    def admin_set_status(
        self, admin_user: User, farmer_id: uuid.UUID, payload: SellerAccountStatusUpdate
    ) -> SellerProfile:
        farmer = self.admin_get(farmer_id)
        farmer.status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"FARMER_STATUS_{payload.status.value}",
                entity_type="farmer_profile",
                entity_id=farmer.id,
                description=payload.note,
            )
        )
        self.db.commit()
        return farmer
