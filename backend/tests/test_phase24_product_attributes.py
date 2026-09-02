"""Phase 24 (universal product attributes) — DB-backed coverage: CREATE /
UPDATE / GET / BACKWARD COMPATIBILITY / SELLER. Pure schema-validation tests
(no DB) live in test_product_attributes_schema_pure.py."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import ProductUnit, VerificationStatus
from app.schemas.product import ProductCreate, ProductUpdate
from app.services.product_service import ProductService
from tests.factories import make_category, make_farmer

SPECS = {"brand": "Samsung", "ram": "8 GB", "storage": "256 GB"}


def _payload(**overrides) -> ProductCreate:
    kwargs = dict(
        name="Samsung Galaxy A56",
        category_id=overrides.pop("category_id"),
        price=Decimal("4500000"),
        unit=ProductUnit.PIECE,
        available_quantity=10,
        minimum_order_quantity=1,
    )
    kwargs.update(overrides)
    return ProductCreate(**kwargs)


# --- CREATE ----------------------------------------------------------------


def test_product_can_be_created_without_attributes(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product = ProductService(db).create(farmer, _payload(category_id=category.id))

    assert product.attributes is None


def test_product_can_be_created_with_attributes(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product = ProductService(db).create(farmer, _payload(category_id=category.id, attributes=SPECS))

    assert product.attributes == SPECS


# --- UPDATE ------------------------------------------------------------


def test_attributes_can_be_updated(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _payload(category_id=category.id))
    assert product.attributes is None

    updated = service.update(farmer, product.id, ProductUpdate(attributes=SPECS))
    assert updated.attributes == SPECS

    replaced = service.update(farmer, product.id, ProductUpdate(attributes={"color": "Black"}))
    assert replaced.attributes == {"color": "Black"}


def test_updating_unrelated_fields_leaves_attributes_untouched(db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _payload(category_id=category.id, attributes=SPECS))

    updated = service.update(farmer, product.id, ProductUpdate(price=Decimal("5000000")))

    assert updated.attributes == SPECS
    assert float(updated.price) == 5000000


# --- BACKWARD COMPATIBILITY --------------------------------------------


def test_existing_product_without_attributes_keeps_working(db):
    """A product created before Phase 24 (no `attributes` in the payload at
    all, not even `None`) must load, update, and serialize exactly as
    before — the new column is additive, not a new requirement."""
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)
    product = service.create(farmer, _payload(category_id=category.id))

    fetched = service.get(farmer, product.id)
    assert fetched.attributes is None

    updated = service.update(farmer, product.id, ProductUpdate(name="Renamed"))
    assert updated.name == "Renamed"
    assert updated.attributes is None


# --- SELLER / API --------------------------------------------------------


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def test_seller_creates_a_product_with_attributes_over_http(client, db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    headers = _auth_headers(farmer.user)

    create = client.post(
        "/api/v1/farmer/products",
        json={
            "name": "Samsung Galaxy A56",
            "category_id": str(category.id),
            "price": 4500000,
            "unit": "PIECE",
            "available_quantity": 10,
            "minimum_order_quantity": 1,
            "attributes": SPECS,
        },
        headers=headers,
    )
    assert create.status_code == 201, create.text
    assert create.json()["attributes"] == SPECS
    product_id = create.json()["id"]

    get_response = client.get(f"/api/v1/farmer/products/{product_id}", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["attributes"] == SPECS

    update = client.put(
        f"/api/v1/farmer/products/{product_id}",
        json={"attributes": {"color": "Black"}},
        headers=headers,
    )
    assert update.status_code == 200
    assert update.json()["attributes"] == {"color": "Black"}


def test_invalid_attributes_payload_rejected_over_http(client, db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    headers = _auth_headers(farmer.user)

    create = client.post(
        "/api/v1/farmer/products",
        json={
            "name": "Bad Product",
            "category_id": str(category.id),
            "price": 1000,
            "unit": "PIECE",
            "available_quantity": 1,
            "minimum_order_quantity": 1,
            "attributes": ["brand", "Samsung"],
        },
        headers=headers,
    )
    assert create.status_code == 422


def test_public_product_detail_returns_attributes(client, db):
    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    product = ProductService(db).create(farmer, _payload(category_id=category.id, attributes=SPECS))
    db.commit()

    response = client.get(f"/api/v1/products/{product.slug}")
    assert response.status_code == 200
    assert response.json()["attributes"] == SPECS
