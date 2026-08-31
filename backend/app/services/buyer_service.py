"""Buyer's own profile/dashboard, and admin buyer management
(list/detail/status)."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import BuyerNotFoundError
from app.models.admin_action import AdminAction
from app.models.buyer import BuyerProfile
from app.models.enums import OrderStatus
from app.models.user import User
from app.repositories.address_repository import AddressRepository
from app.repositories.buyer_repository import BuyerProfileRepository
from app.repositories.favorite_repository import FavoriteRepository
from app.repositories.order_repository import OrderRepository
from app.schemas.buyer import (
    BuyerDashboardResponse,
    BuyerListFilters,
    BuyerProfileUpdate,
    BuyerStatusUpdate,
    BuyerVerificationUpdate,
)

_PROFILE_COMPLETION_CHECKS = 4  # company_name, business_type, description, address


class BuyerService:
    def __init__(self, db: Session):
        self.db = db
        self.buyers = BuyerProfileRepository(db)
        self.addresses = AddressRepository(db)
        self.favorites = FavoriteRepository(db)
        self.orders = OrderRepository(db)

    def update_profile(self, buyer: BuyerProfile, payload: BuyerProfileUpdate) -> BuyerProfile:
        if payload.company_name is not None:
            buyer.company_name = payload.company_name
        if payload.business_type is not None:
            buyer.business_type = payload.business_type
        if payload.tax_id is not None:
            buyer.tax_id = payload.tax_id
        if payload.description is not None:
            buyer.description = payload.description
        self.db.commit()
        return buyer

    def _profile_completion_percentage(self, buyer: BuyerProfile) -> int:
        # tax_id is deliberately excluded — it's optional and Phase 5 spec §14
        # says not to make it mandatory for completion.
        has_address = self.addresses.count_by_user(buyer.user_id) > 0
        checks = [
            bool(buyer.company_name and buyer.company_name.strip()),
            buyer.business_type is not None,
            bool(buyer.description and buyer.description.strip()),
            has_address,
        ]
        assert len(checks) == _PROFILE_COMPLETION_CHECKS
        return round(100 * sum(checks) / len(checks))

    def get_dashboard(self, buyer: BuyerProfile) -> BuyerDashboardResponse:
        total_spent = self.orders.sum_total_amount_by_buyer(buyer.id, status=OrderStatus.COMPLETED)

        return BuyerDashboardResponse(
            total_orders=self.orders.count_by_buyer(buyer.id),
            pending_orders=self.orders.count_pending_by_buyer(buyer.id),
            completed_orders=self.orders.count_by_buyer(buyer.id, status=OrderStatus.COMPLETED),
            cancelled_orders=self.orders.count_by_buyer(buyer.id, status=OrderStatus.CANCELLED),
            total_spent=float(total_spent),
            favorite_products=self.favorites.count_product_favorites(buyer.id),
            favorite_farmers=self.favorites.count_farmer_favorites(buyer.id),
            saved_addresses=self.addresses.count_by_user(buyer.user_id),
            rating=float(buyer.rating),
            profile_completion_percentage=self._profile_completion_percentage(buyer),
        )

    # --- Admin ---------------------------------------------------------

    def admin_list(
        self, filters: BuyerListFilters, *, page: int, page_size: int
    ) -> tuple[list[BuyerProfile], int]:
        return self.buyers.list_paginated(
            business_type=filters.business_type,
            status=filters.status,
            min_rating=filters.min_rating,
            created_after=filters.created_after,
            created_before=filters.created_before,
            search=filters.search,
            page=page,
            page_size=page_size,
        )

    def admin_get(self, buyer_id: uuid.UUID) -> BuyerProfile:
        buyer = self.buyers.get(buyer_id)
        if buyer is None:
            raise BuyerNotFoundError("Buyer not found")
        return buyer

    def admin_set_status(
        self, admin_user: User, buyer_id: uuid.UUID, payload: BuyerStatusUpdate
    ) -> BuyerProfile:
        buyer = self.admin_get(buyer_id)
        buyer.status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"BUYER_STATUS_{payload.status.value}",
                entity_type="buyer_profile",
                entity_id=buyer.id,
                description=payload.note,
            )
        )
        self.db.commit()
        return buyer

    def admin_set_verification(
        self, admin_user: User, buyer_id: uuid.UUID, payload: BuyerVerificationUpdate
    ) -> BuyerProfile:
        """Phase 19 spec §13-14 — business verification review, same shape
        as `FarmerService`'s verification endpoint. Review-only: nothing in
        checkout/RFQ/order flows currently gates on `verification_status`
        (see docs/business-logic.md §22 for the scoping note), so changing
        it has no side effect on the buyer's ability to trade yet."""
        buyer = self.admin_get(buyer_id)
        buyer.verification_status = payload.status
        self.db.add(
            AdminAction(
                admin_user_id=admin_user.id,
                action=f"BUYER_VERIFICATION_{payload.status.value}",
                entity_type="buyer_profile",
                entity_id=buyer.id,
                description=payload.note,
            )
        )
        self.db.commit()
        return buyer
