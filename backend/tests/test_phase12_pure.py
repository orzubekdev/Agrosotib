"""Pure logic — no DB needed. Pickup code hashing (spec §69-70) and Pydantic
schema validation for the new marketplace/review/search schemas."""

import uuid

import pytest
from pydantic import ValidationError

from app.schemas.product import ProductSearchFilters, ProductSort, ProductSuggestion
from app.schemas.product_review import ProductReviewCreate, ProductReviewUpdate
from app.services.order_service import _hash_pickup_code


def test_hash_pickup_code_is_deterministic():
    assert _hash_pickup_code("123456") == _hash_pickup_code("123456")


def test_hash_pickup_code_differs_for_different_codes():
    assert _hash_pickup_code("123456") != _hash_pickup_code("654321")


def test_hash_pickup_code_is_not_reversible_plaintext():
    digest = _hash_pickup_code("123456")
    assert digest != "123456"
    assert len(digest) == 64  # sha256 hex digest


def test_product_search_filters_accepts_farmer_id():
    filters = ProductSearchFilters(farmer_id=uuid.uuid4(), sort=ProductSort.NEWEST)
    assert filters.farmer_id is not None


def test_product_suggestion_schema():
    suggestion = ProductSuggestion(id=uuid.uuid4(), name="Pomidor", slug="pomidor")
    assert suggestion.name == "Pomidor"


def test_review_rating_must_be_in_1_to_5():
    ProductReviewCreate(rating=1)
    ProductReviewCreate(rating=5)
    with pytest.raises(ValidationError):
        ProductReviewCreate(rating=0)
    with pytest.raises(ValidationError):
        ProductReviewCreate(rating=6)


def test_review_images_capped_at_ten():
    ProductReviewCreate(rating=5, images=["a"] * 10)
    with pytest.raises(ValidationError):
        ProductReviewCreate(rating=5, images=["a"] * 11)


def test_review_update_all_fields_optional():
    payload = ProductReviewUpdate()
    assert payload.rating is None
    assert payload.comment is None
    assert payload.images is None
