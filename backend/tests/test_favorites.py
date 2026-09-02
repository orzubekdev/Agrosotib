"""Buyer favorites — farmer/product add/remove, idempotent duplicates,
not-found handling (DB required)."""

import uuid

import pytest

from app.core.exceptions import FavoriteNotFoundError, ProductNotFoundError, SellerNotFoundError
from app.services.favorite_service import FavoriteService
from tests.factories import make_buyer, make_farmer, make_product


def test_favorite_farmer(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    service = FavoriteService(db)

    favorite = service.add_farmer_favorite(buyer, farmer.id)

    assert favorite.buyer_id == buyer.id
    assert favorite.farmer_id == farmer.id


def test_remove_favorite_farmer(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    service = FavoriteService(db)
    service.add_farmer_favorite(buyer, farmer.id)

    service.remove_farmer_favorite(buyer, farmer.id)

    with pytest.raises(FavoriteNotFoundError):
        service.remove_farmer_favorite(buyer, farmer.id)


def test_duplicate_favorite_farmer_is_idempotent(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    service = FavoriteService(db)

    first = service.add_farmer_favorite(buyer, farmer.id)
    second = service.add_farmer_favorite(buyer, farmer.id)

    assert first.id == second.id


def test_favorite_unknown_farmer_404s(db):
    buyer = make_buyer(db)
    service = FavoriteService(db)

    with pytest.raises(SellerNotFoundError):
        service.add_farmer_favorite(buyer, uuid.uuid4())


def test_favorite_product(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    service = FavoriteService(db)

    favorite = service.add_product_favorite(buyer, product.id)

    assert favorite.product_id == product.id


def test_remove_favorite_product(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    service = FavoriteService(db)
    service.add_product_favorite(buyer, product.id)

    service.remove_product_favorite(buyer, product.id)

    with pytest.raises(FavoriteNotFoundError):
        service.remove_product_favorite(buyer, product.id)


def test_duplicate_favorite_product_is_idempotent(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    service = FavoriteService(db)

    first = service.add_product_favorite(buyer, product.id)
    second = service.add_product_favorite(buyer, product.id)

    assert first.id == second.id


def test_favorite_unknown_product_404s(db):
    buyer = make_buyer(db)
    service = FavoriteService(db)

    with pytest.raises(ProductNotFoundError):
        service.add_product_favorite(buyer, uuid.uuid4())


def test_list_favorite_farmers_resolves_farmer_info(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db, business_name="Alpha Farm")
    service = FavoriteService(db)
    service.add_farmer_favorite(buyer, farmer.id)

    page = service.list_farmer_favorites(buyer, page=1, page_size=20)

    assert page.total == 1
    assert page.items[0].business_name == "Alpha Farm"
    assert page.items[0].farmer_id == farmer.id


def test_list_favorite_products_resolves_product_info(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    product = make_product(db, farmer, name="Pomidor")
    service = FavoriteService(db)
    service.add_product_favorite(buyer, product.id)

    page = service.list_product_favorites(buyer, page=1, page_size=20)

    assert page.total == 1
    assert page.items[0].name == "Pomidor"


def test_favorites_are_scoped_to_buyer(db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    farmer = make_farmer(db)
    service = FavoriteService(db)
    service.add_farmer_favorite(buyer_a, farmer.id)

    page_b = service.list_farmer_favorites(buyer_b, page=1, page_size=20)

    assert page_b.total == 0
