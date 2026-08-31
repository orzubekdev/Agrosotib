"""HTTP-level product/cart/category endpoint tests — routing, role
protection, and response shapes on top of what the service-level tests
already cover. DB required (see tests/conftest.py)."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import ProductUnit, VerificationStatus
from app.schemas.product import ProductCreate
from app.services.product_service import ProductService
from tests.factories import make_buyer, make_category, make_driver, make_farmer

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 20


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def _active_farmer(db):
    return make_farmer(db, verification_status=VerificationStatus.APPROVED)


def _create_product(db, farmer, category, **kwargs):
    payload = ProductCreate(
        name=kwargs.pop("name", "Pomidor"),
        category_id=category.id,
        price=kwargs.pop("price", Decimal("8000")),
        unit=ProductUnit.KG,
        available_quantity=kwargs.pop("available_quantity", 100),
        minimum_order_quantity=10,
        **kwargs,
    )
    return ProductService(db).create(farmer, payload)


def test_farmer_products_require_authentication(client):
    response = client.get("/api/v1/farmer/products")
    assert response.status_code == 401


def test_non_farmer_blocked_from_farmer_products(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/farmer/products", headers=_auth_headers(driver.user))
    assert response.status_code == 403


def test_farmer_product_crud_over_http(client, db):
    farmer = _active_farmer(db)
    category = make_category(db)
    headers = _auth_headers(farmer.user)

    create = client.post(
        "/api/v1/farmer/products",
        json={
            "name": "Pomidor",
            "category_id": str(category.id),
            "price": 8000,
            "unit": "KG",
            "available_quantity": 100,
            "minimum_order_quantity": 10,
        },
        headers=headers,
    )
    assert create.status_code == 201, create.text
    product_id = create.json()["id"]
    assert create.json()["status"] == "ACTIVE"
    assert create.json()["slug"] == "pomidor"

    listing = client.get("/api/v1/farmer/products", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    updated = client.put(
        f"/api/v1/farmer/products/{product_id}", json={"price": 9500}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == 9500.0

    status_patch = client.patch(
        f"/api/v1/farmer/products/{product_id}/status", json={"status": "INACTIVE"}, headers=headers
    )
    assert status_patch.status_code == 200
    assert status_patch.json()["status"] == "INACTIVE"

    deleted = client.delete(f"/api/v1/farmer/products/{product_id}", headers=headers)
    assert deleted.status_code == 200

    gone = client.get(f"/api/v1/farmer/products/{product_id}", headers=headers)
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "PRODUCT_NOT_FOUND"


def test_farmer_product_ownership_over_http(client, db):
    farmer_a = _active_farmer(db)
    farmer_b = _active_farmer(db)
    category = make_category(db)
    product = _create_product(db, farmer_a, category)

    response = client.get(
        f"/api/v1/farmer/products/{product.id}", headers=_auth_headers(farmer_b.user)
    )

    assert response.status_code == 403


def test_product_image_upload_over_http(client, db):
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _create_product(db, farmer, category)
    headers = _auth_headers(farmer.user)

    response = client.post(
        f"/api/v1/farmer/products/{product.id}/images",
        files={"file": ("photo.png", PNG_BYTES, "image/png")},
        headers=headers,
    )

    assert response.status_code == 201, response.text
    assert response.json()["sort_order"] == 0


def test_public_product_list_and_detail_over_http(client, db):
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _create_product(db, farmer, category, name="Public Pomidor")

    listing = client.get("/api/v1/products")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    detail = client.get(f"/api/v1/products/{product.slug}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Public Pomidor"
    assert "phone" not in detail.json()["farmer"]


def test_public_product_search_over_http(client, db):
    farmer = _active_farmer(db)
    category = make_category(db)
    _create_product(db, farmer, category, name="Qizil pomidor")

    response = client.get("/api/v1/products/search", params={"q": "pomidor"})

    assert response.status_code == 200
    assert response.json()["total"] == 1


def test_categories_endpoint_over_http(client, db):
    from app.schemas.category import ProductCategoryCreate
    from app.services.category_service import CategoryService

    CategoryService(db).create(ProductCategoryCreate(name="Sabzavotlar"))

    response = client.get("/api/v1/categories")

    assert response.status_code == 200
    assert any(c["name"] == "Sabzavotlar" for c in response.json())


def test_cart_flow_over_http(client, db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _create_product(db, farmer, category)
    headers = _auth_headers(buyer.user)

    add = client.post(
        "/api/v1/buyer/cart/items",
        json={"product_id": str(product.id), "quantity": 20},
        headers=headers,
    )
    assert add.status_code == 201, add.text
    assert len(add.json()["items"]) == 1
    item_id = add.json()["items"][0]["id"]

    updated = client.put(
        f"/api/v1/buyer/cart/items/{item_id}", json={"quantity": 30}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["items"][0]["quantity"] == 30

    validation = client.get("/api/v1/buyer/cart/validate", headers=headers)
    assert validation.status_code == 200
    assert validation.json()["is_valid"] is True

    removed = client.delete(f"/api/v1/buyer/cart/items/{item_id}", headers=headers)
    assert removed.status_code == 200
    assert removed.json()["items"] == []


def test_cart_quantity_too_high_over_http(client, db):
    buyer = make_buyer(db)
    farmer = _active_farmer(db)
    category = make_category(db)
    product = _create_product(db, farmer, category, available_quantity=10)
    headers = _auth_headers(buyer.user)

    response = client.post(
        "/api/v1/buyer/cart/items",
        json={"product_id": str(product.id), "quantity": 999},
        headers=headers,
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "QUANTITY_TOO_HIGH"


def test_non_buyer_blocked_from_cart(client, db):
    farmer = _active_farmer(db)
    response = client.get("/api/v1/buyer/cart", headers=_auth_headers(farmer.user))
    assert response.status_code == 403
