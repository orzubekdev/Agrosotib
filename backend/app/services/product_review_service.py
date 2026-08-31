"""Per-product reviews, tied to a specific delivered order item (Phase 12
spec §14-15) — distinct from `Rating` (Phase 8), which rates the farmer/
driver as a person. One review per order item; a buyer can only review an
item from their own COMPLETED order."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import (
    DuplicateReviewError,
    ForbiddenError,
    OrderItemNotFoundError,
    ReviewNotAllowedError,
    ReviewNotFoundError,
)
from app.models.buyer import BuyerProfile
from app.models.enums import OrderStatus
from app.models.product_review import ProductReview
from app.repositories.order_repository import OrderItemRepository, OrderRepository
from app.repositories.product_repository import ProductRepository
from app.repositories.product_review_repository import ProductReviewRepository
from app.schemas.pagination import Page
from app.schemas.product_review import (
    ProductReviewListItem,
    ProductReviewRead,
    ProductReviewUpdate,
    ReviewBuyerSummary,
)


class ProductReviewService:
    def __init__(self, db: Session):
        self.db = db
        self.reviews = ProductReviewRepository(db)
        self.order_items = OrderItemRepository(db)
        self.orders = OrderRepository(db)
        self.products = ProductRepository(db)

    def _recompute_aggregate(self, product_id: uuid.UUID) -> None:
        average, count = self.reviews.aggregate_for_product(product_id)
        product = self.products.get(product_id)
        if product is not None:
            product.average_rating = average
            product.review_count = count

    def create(
        self,
        buyer: BuyerProfile,
        order_id: uuid.UUID,
        item_id: uuid.UUID,
        rating: int,
        comment: str | None,
        images: list[str] | None,
    ) -> ProductReviewRead:
        order = self.orders.get_owned_by_buyer(order_id, buyer.id)
        if order is None:
            raise OrderItemNotFoundError("Order item not found")
        if order.status != OrderStatus.COMPLETED:
            raise ReviewNotAllowedError("Only a completed order can be reviewed")

        item = self.order_items.get(item_id)
        if item is None or item.order_id != order.id or item.product_id is None:
            raise OrderItemNotFoundError("Order item not found")

        if self.reviews.get_by_order_item(item.id) is not None:
            raise DuplicateReviewError("This order item has already been reviewed")

        review = ProductReview(
            product_id=item.product_id,
            buyer_id=buyer.id,
            order_item_id=item.id,
            rating=rating,
            comment=comment,
            images=images,
        )
        self.reviews.create(review)
        self._recompute_aggregate(item.product_id)
        self.db.commit()
        return ProductReviewRead.model_validate(review)

    def _get_owned(self, buyer: BuyerProfile, review_id: uuid.UUID) -> ProductReview:
        review = self.reviews.get(review_id)
        if review is None:
            raise ReviewNotFoundError("Review not found")
        if review.buyer_id != buyer.id:
            raise ForbiddenError("You do not have access to this review")
        return review

    def update(
        self, buyer: BuyerProfile, review_id: uuid.UUID, payload: ProductReviewUpdate
    ) -> ProductReviewRead:
        review = self._get_owned(buyer, review_id)
        if payload.rating is not None:
            review.rating = payload.rating
        if payload.comment is not None:
            review.comment = payload.comment
        if payload.images is not None:
            review.images = payload.images
        self._recompute_aggregate(review.product_id)
        self.db.commit()
        return ProductReviewRead.model_validate(review)

    def delete(self, buyer: BuyerProfile, review_id: uuid.UUID) -> None:
        review = self._get_owned(buyer, review_id)
        product_id = review.product_id
        self.reviews.delete(review)
        self._recompute_aggregate(product_id)
        self.db.commit()

    def list_for_product(
        self, product_id: uuid.UUID, *, page: int, page_size: int
    ) -> Page[ProductReviewListItem]:
        items, total = self.reviews.list_by_product_paginated(
            product_id, page=page, page_size=page_size
        )
        rows = [
            ProductReviewListItem(
                id=r.id,
                buyer=ReviewBuyerSummary(id=r.buyer.id, company_name=r.buyer.company_name),
                rating=r.rating,
                comment=r.comment,
                images=r.images,
                created_at=r.created_at,
            )
            for r in items
        ]
        return Page.of(rows, page=page, page_size=page_size, total=total)
