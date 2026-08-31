"""Per-product reviews (Phase 12 spec §14-15, §59) — distinct from
`/ratings` (Phase 8's buyer->farmer/driver person ratings)."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_buyer
from app.models.buyer import BuyerProfile
from app.schemas.pagination import Page
from app.schemas.product_review import (
    ProductReviewCreate,
    ProductReviewListItem,
    ProductReviewRead,
    ProductReviewUpdate,
)
from app.services.product_review_service import ProductReviewService

product_router = APIRouter(prefix="/products", tags=["reviews"])
order_router = APIRouter(prefix="/orders", tags=["reviews"])
review_router = APIRouter(prefix="/reviews", tags=["reviews"])


def get_review_service(db: Session = Depends(get_db)) -> ProductReviewService:
    return ProductReviewService(db)


@product_router.get(
    "/{product_id}/reviews",
    response_model=Page[ProductReviewListItem],
    summary="Public reviews for a product",
)
def list_product_reviews(
    product_id: uuid.UUID,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    service: ProductReviewService = Depends(get_review_service),
) -> Page[ProductReviewListItem]:
    return service.list_for_product(product_id, page=page, page_size=page_size)


@order_router.post(
    "/{order_id}/items/{item_id}/review",
    response_model=ProductReviewRead,
    status_code=201,
    summary="Review a purchased, delivered product",
    description="Only for a COMPLETED order's own item — one review per order item (spec §14-15).",
    responses={
        400: {"description": "REVIEW_NOT_ALLOWED"},
        404: {"description": "ORDER_ITEM_NOT_FOUND"},
        409: {"description": "DUPLICATE_REVIEW"},
    },
)
def create_review(
    order_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: ProductReviewCreate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: ProductReviewService = Depends(get_review_service),
) -> ProductReviewRead:
    return service.create(buyer, order_id, item_id, payload.rating, payload.comment, payload.images)


@review_router.put(
    "/{review_id}",
    response_model=ProductReviewRead,
    summary="Edit my review",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "REVIEW_NOT_FOUND"}},
)
def update_review(
    review_id: uuid.UUID,
    payload: ProductReviewUpdate,
    buyer: BuyerProfile = Depends(require_buyer),
    service: ProductReviewService = Depends(get_review_service),
) -> ProductReviewRead:
    return service.update(buyer, review_id, payload)


@review_router.delete(
    "/{review_id}",
    status_code=204,
    summary="Delete my review",
    responses={403: {"description": "FORBIDDEN"}, 404: {"description": "REVIEW_NOT_FOUND"}},
)
def delete_review(
    review_id: uuid.UUID,
    buyer: BuyerProfile = Depends(require_buyer),
    service: ProductReviewService = Depends(get_review_service),
) -> None:
    service.delete(buyer, review_id)
