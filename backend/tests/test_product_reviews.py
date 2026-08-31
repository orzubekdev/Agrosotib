"""Per-product reviews — one per order item, only for a COMPLETED order,
owner-only edit/delete, product aggregate recompute (Phase 12 spec §14-15,
§59). DB required."""

import pytest

from app.core.exceptions import (
    DuplicateReviewError,
    ForbiddenError,
    OrderItemNotFoundError,
    ReviewNotAllowedError,
)
from app.models.enums import OrderStatus, VerificationStatus
from app.schemas.product_review import ProductReviewUpdate
from app.services.product_review_service import ProductReviewService
from tests.factories import (
    make_address,
    make_buyer,
    make_farmer,
    make_order,
    make_order_item,
    make_product,
)


def _completed_order_item(db, *, buyer=None):
    buyer = buyer or make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    pickup = make_address(db)
    product = make_product(db, farmer)
    order = make_order(db, buyer, farmer, pickup, status=OrderStatus.COMPLETED)
    item = make_order_item(db, order, product)
    return buyer, order, item, product


def test_create_review_on_completed_order(db):
    buyer, order, item, product = _completed_order_item(db)
    service = ProductReviewService(db)

    review = service.create(buyer, order.id, item.id, 5, "Juda yaxshi", None)

    assert review.rating == 5
    db.refresh(product)
    assert product.review_count == 1
    assert float(product.average_rating) == 5.0


def test_duplicate_review_on_same_item_rejected(db):
    buyer, order, item, _ = _completed_order_item(db)
    service = ProductReviewService(db)
    service.create(buyer, order.id, item.id, 5, None, None)

    with pytest.raises(DuplicateReviewError):
        service.create(buyer, order.id, item.id, 3, None, None)


def test_review_on_non_completed_order_rejected(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    pickup = make_address(db)
    product = make_product(db, farmer)
    order = make_order(db, buyer, farmer, pickup, status=OrderStatus.PENDING)
    item = make_order_item(db, order, product)

    with pytest.raises(ReviewNotAllowedError):
        ProductReviewService(db).create(buyer, order.id, item.id, 5, None, None)


def test_review_on_someone_elses_order_is_not_found(db):
    buyer, order, item, _ = _completed_order_item(db)
    other_buyer = make_buyer(db)

    with pytest.raises(OrderItemNotFoundError):
        ProductReviewService(db).create(other_buyer, order.id, item.id, 5, None, None)


def test_average_rating_recomputes_across_multiple_reviews(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    pickup = make_address(db)
    product = make_product(db, farmer)
    service = ProductReviewService(db)

    for rating in (5, 3):
        buyer = make_buyer(db)
        order = make_order(db, buyer, farmer, pickup, status=OrderStatus.COMPLETED)
        item = make_order_item(db, order, product)
        service.create(buyer, order.id, item.id, rating, None, None)

    db.refresh(product)
    assert product.review_count == 2
    assert float(product.average_rating) == 4.0


def test_owner_can_update_and_delete_their_review(db):
    buyer, order, item, product = _completed_order_item(db)
    service = ProductReviewService(db)
    review = service.create(buyer, order.id, item.id, 2, None, None)

    updated = service.update(buyer, review.id, ProductReviewUpdate(rating=4))
    assert updated.rating == 4
    db.refresh(product)
    assert float(product.average_rating) == 4.0

    service.delete(buyer, review.id)
    db.refresh(product)
    assert product.review_count == 0
    assert product.average_rating is None


def test_non_owner_cannot_update_review(db):
    buyer, order, item, _ = _completed_order_item(db)
    other_buyer = make_buyer(db)
    review = ProductReviewService(db).create(buyer, order.id, item.id, 5, None, None)

    with pytest.raises(ForbiddenError):
        ProductReviewService(db).update(other_buyer, review.id, ProductReviewUpdate(rating=1))
