"""Phase 23 (farmer -> seller domain migration) regression coverage.

Structured to match the phase's own checklist:
  ROLE / AUTHORIZATION / PRODUCTS / ORDERS / REVIEWS / DATABASE / API

Most of this is DB-backed (see tests/conftest.py — the `db` fixture builds
the schema by running the real Alembic chain to `head`, so these tests are
also, incidentally, a regression check that the Phase 23 migrations apply
cleanly as part of the normal test-suite bootstrap). The one true
before/after migration replay — an existing FARMER user with products,
orders, and a review, migrated against a database that isn't already at
`head` — was validated separately against a live Postgres instance and is
written up in docs/PHASE_23_FARMER_TO_SELLER.md; it isn't reproduced as a
pytest case because this suite's `db` fixture always starts from a
fresh-at-head schema, not an older revision.
"""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import UserRole
from app.schemas.auth import SELECTABLE_ROLES
from app.services.product_service import ProductService
from tests.factories import (
    make_buyer,
    make_category,
    make_farmer,
    make_order,
    make_order_item,
    make_product,
    make_product_review,
)


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


# --- ROLE --------------------------------------------------------------


def test_selectable_roles_no_longer_offers_farmer():
    assert UserRole.FARMER not in SELECTABLE_ROLES
    assert UserRole.SELLER in SELECTABLE_ROLES


def test_farmer_enum_value_still_exists_for_compatibility():
    # Retired from selection, not deleted — see docs/PHASE_23_FARMER_TO_SELLER.md.
    assert UserRole.FARMER.value == "FARMER"


def test_new_seller_signup_gets_seller_role(db):
    farmer = make_farmer(db)
    assert farmer.user.role == UserRole.SELLER


def test_select_role_endpoint_rejects_farmer(client, db):
    from tests.factories import make_user

    user = make_user(db, role=None)
    headers = _auth_headers(user)
    response = client.post(
        "/api/v1/auth/select-role",
        json={"role": "FARMER", "business_name": "Test LLC"},
        headers=headers,
    )
    assert response.status_code == 422


def test_select_role_endpoint_accepts_seller(client, db):
    from tests.factories import make_user

    user = make_user(db, role=None)
    headers = _auth_headers(user)
    response = client.post(
        "/api/v1/auth/select-role",
        json={"role": "SELLER", "business_name": "Test LLC"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["role"] == "SELLER"


# --- AUTHORIZATION -------------------------------------------------------


def test_seller_can_access_seller_only_endpoint(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/farmer/profile", headers=_auth_headers(farmer.user))
    assert response.status_code == 200


def test_buyer_cannot_access_seller_only_endpoint(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/farmer/profile", headers=_auth_headers(buyer.user))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


# --- PRODUCTS --------------------------------------------------------------


def test_seller_creates_product_with_synced_seller_id(db):
    from app.models.enums import ProductUnit, VerificationStatus
    from app.schemas.product import ProductCreate

    farmer = make_farmer(db, verification_status=VerificationStatus.APPROVED)
    category = make_category(db)
    service = ProductService(db)

    product = service.create(
        farmer,
        ProductCreate(
            name="Pomidor",
            category_id=category.id,
            price=8000,
            unit=ProductUnit.KG,
            available_quantity=100,
            minimum_order_quantity=10,
        ),
    )

    assert product.farmer_id == farmer.id
    assert product.seller_id == farmer.id
    assert product.farmer_id == product.seller_id


def test_factory_products_have_matching_farmer_and_seller_id(db):
    farmer = make_farmer(db)
    product = make_product(db, farmer)
    assert product.farmer_id == product.seller_id == farmer.id


# --- ORDERS ------------------------------------------------------------


def test_factory_orders_have_matching_farmer_and_seller_id(db):
    from tests.factories import make_address

    farmer = make_farmer(db)
    buyer = make_buyer(db)
    address = make_address(db, farmer.user)
    order = make_order(db, buyer, farmer, address)
    assert order.farmer_id == order.seller_id == farmer.id


# --- REVIEWS -------------------------------------------------------------


def test_review_resolves_through_seller_owned_product(db):
    farmer = make_farmer(db)
    buyer = make_buyer(db)
    product = make_product(db, farmer)
    from tests.factories import make_address

    address = make_address(db, farmer.user)
    order = make_order(db, buyer, farmer, address)
    order_item = make_order_item(db, order, product)

    review = make_product_review(db, buyer, product, order_item, rating=5, comment="Great")

    assert review.product_id == product.id
    assert product.seller_id == farmer.id
    assert review.order_item_id == order_item.id


# --- API -----------------------------------------------------------------


def test_admin_can_still_verify_a_seller(db):
    """Mirrors tests/test_admin_farmers.py's service-level convention —
    confirms SellerService.admin_set_verification (renamed from
    FarmerService.admin_set_verification) still works end to end after the
    Phase 23 rename."""
    from app.models.enums import VerificationStatus
    from app.schemas.farmer import SellerVerificationUpdate
    from app.services.farmer_service import SellerService
    from tests.factories import make_user

    farmer = make_farmer(db, verification_status=VerificationStatus.PENDING)
    admin = make_user(db, UserRole.ADMIN)
    service = SellerService(db)

    updated = service.admin_set_verification(
        admin, farmer.id, SellerVerificationUpdate(status=VerificationStatus.APPROVED)
    )

    assert updated.verification_status == VerificationStatus.APPROVED
