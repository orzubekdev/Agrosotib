"""Post-delivery rating — buyer rates farmer and/or driver once an order is
COMPLETED (Phase 8 spec §40-41). Reuses the Phase 2 `ratings` table."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import DuplicateRatingError, InvalidRatingError, OrderNotFoundError
from app.models.buyer import BuyerProfile
from app.models.enums import OrderStatus
from app.models.rating import Rating
from app.repositories.order_repository import OrderRepository
from app.repositories.rating_repository import RatingRepository
from app.schemas.rating import RatableTarget, RatingCreate


class RatingService:
    def __init__(self, db: Session):
        self.db = db
        self.orders = OrderRepository(db)
        self.ratings = RatingRepository(db)

    def ratable_targets(self, buyer: BuyerProfile, order_id: uuid.UUID) -> list[RatableTarget]:
        order = self.orders.get_owned_by_buyer(order_id, buyer.id)
        if order is None:
            raise OrderNotFoundError("Order not found")
        if order.status != OrderStatus.COMPLETED:
            return []

        existing = {r.to_user_id for r in self.ratings.list_for_order_from(order_id, buyer.user_id)}

        targets = [
            RatableTarget(
                target="FARMER",
                user_id=order.farmer.user_id,
                display_name=order.farmer.business_name,
                already_rated=order.farmer.user_id in existing,
            )
        ]

        assignment = (
            order.delivery_request.assignments[-1]
            if order.delivery_request and order.delivery_request.assignments
            else None
        )
        if assignment is not None and assignment.completed_at is not None:
            driver_user_id = assignment.driver.user_id
            targets.append(
                RatableTarget(
                    target="DRIVER",
                    user_id=driver_user_id,
                    display_name=assignment.driver.user.full_name or "Driver",
                    already_rated=driver_user_id in existing,
                )
            )
        return targets

    def rate(self, buyer: BuyerProfile, payload: RatingCreate) -> Rating:
        order = self.orders.get_owned_by_buyer(payload.order_id, buyer.id)
        if order is None:
            raise OrderNotFoundError("Order not found")
        if order.status != OrderStatus.COMPLETED:
            raise InvalidRatingError("Order must be COMPLETED before it can be rated")

        if payload.target == "FARMER":
            to_user_id = order.farmer.user_id
        else:
            assignment = (
                order.delivery_request.assignments[-1]
                if order.delivery_request and order.delivery_request.assignments
                else None
            )
            if assignment is None or assignment.completed_at is None:
                raise InvalidRatingError("No completed driver assignment on this order")
            to_user_id = assignment.driver.user_id

        if self.ratings.exists(payload.order_id, buyer.user_id, to_user_id):
            raise DuplicateRatingError("You have already rated this target for this order")

        rating = Rating(
            order_id=payload.order_id,
            from_user_id=buyer.user_id,
            to_user_id=to_user_id,
            rating=payload.rating,
            review=payload.review,
        )
        self.db.add(rating)
        self._recompute_target_rating(payload.target, to_user_id)
        self.db.commit()
        return rating

    def _recompute_target_rating(self, target: str, to_user_id: uuid.UUID) -> None:
        average = self.ratings.average_for_user(to_user_id)
        if target == "FARMER":
            from app.repositories.farmer_repository import FarmerProfileRepository

            farmer = FarmerProfileRepository(self.db).get_by_user_id(to_user_id)
            if farmer is not None:
                farmer.rating = average
        else:
            from app.repositories.driver_repository import DriverProfileRepository

            driver = DriverProfileRepository(self.db).get_by_user_id(to_user_id)
            if driver is not None:
                driver.rating = average
