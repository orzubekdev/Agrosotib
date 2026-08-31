"""HTTP-level buyer/favorites/admin-buyers endpoint tests — routing, role
protection, and response shapes on top of what the service-level tests
already cover. DB required (see tests/conftest.py)."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import BuyerStatus, UserRole
from tests.factories import make_buyer, make_driver, make_farmer, make_user


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def test_buyer_endpoints_require_authentication(client):
    response = client.get("/api/v1/buyer/profile")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_non_buyer_is_blocked(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/buyer/profile", headers=_auth_headers(farmer.user))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_driver_is_blocked_from_buyer_endpoints(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/buyer/profile", headers=_auth_headers(driver.user))
    assert response.status_code == 403


def test_get_and_update_profile(client, db):
    buyer = make_buyer(db, company_name="Original Name")
    headers = _auth_headers(buyer.user)

    get_response = client.get("/api/v1/buyer/profile", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["company_name"] == "Original Name"
    assert get_response.json()["phone"] == buyer.user.phone

    put_response = client.put(
        "/api/v1/buyer/profile", json={"company_name": "Updated Name"}, headers=headers
    )
    assert put_response.status_code == 200
    assert put_response.json()["company_name"] == "Updated Name"


def test_address_crud_over_http(client, db):
    buyer = make_buyer(db)
    headers = _auth_headers(buyer.user)

    create = client.post(
        "/api/v1/buyer/addresses",
        json={
            "address_line": "Registon",
            "city": "Samarqand",
            "latitude": 39.65,
            "longitude": 66.97,
        },
        headers=headers,
    )
    assert create.status_code == 201, create.text
    address_id = create.json()["id"]

    listing = client.get("/api/v1/buyer/addresses", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    detail = client.get(f"/api/v1/buyer/addresses/{address_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["city"] == "Samarqand"

    updated = client.put(
        f"/api/v1/buyer/addresses/{address_id}", json={"city": "Buxoro"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["city"] == "Buxoro"

    deleted = client.delete(f"/api/v1/buyer/addresses/{address_id}", headers=headers)
    assert deleted.status_code == 204

    gone = client.get(f"/api/v1/buyer/addresses/{address_id}", headers=headers)
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "ADDRESS_NOT_FOUND"


def test_address_invalid_location_over_http(client, db):
    buyer = make_buyer(db)
    response = client.post(
        "/api/v1/buyer/addresses",
        json={"address_line": "Bad", "latitude": 999, "longitude": 1},
        headers=_auth_headers(buyer.user),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_LOCATION"


def test_address_ownership_over_http(client, db):
    buyer_a = make_buyer(db)
    buyer_b = make_buyer(db)
    headers_a = _auth_headers(buyer_a.user)
    create = client.post(
        "/api/v1/buyer/addresses",
        json={"address_line": "A", "latitude": 1, "longitude": 1},
        headers=headers_a,
    )
    address_id = create.json()["id"]

    response = client.get(
        f"/api/v1/buyer/addresses/{address_id}", headers=_auth_headers(buyer_b.user)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_dashboard_over_http(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/buyer/dashboard", headers=_auth_headers(buyer.user))

    assert response.status_code == 200
    body = response.json()
    assert body["total_orders"] == 0
    assert "profile_completion_percentage" in body


def test_favorite_farmer_over_http(client, db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    headers = _auth_headers(buyer.user)

    add = client.post(f"/api/v1/buyer/favorites/farmer/{farmer.id}", headers=headers)
    assert add.status_code == 200

    listing = client.get("/api/v1/buyer/favorites/farmers", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    remove = client.delete(f"/api/v1/buyer/favorites/farmer/{farmer.id}", headers=headers)
    assert remove.status_code == 200

    remove_again = client.delete(f"/api/v1/buyer/favorites/farmer/{farmer.id}", headers=headers)
    assert remove_again.status_code == 404
    assert remove_again.json()["error"]["code"] == "FAVORITE_NOT_FOUND"


def test_suspended_buyer_cannot_favorite(client, db):
    buyer = make_buyer(db, status=BuyerStatus.SUSPENDED)
    farmer = make_farmer(db)

    response = client.post(
        f"/api/v1/buyer/favorites/farmer/{farmer.id}", headers=_auth_headers(buyer.user)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "BUYER_SUSPENDED"


def test_suspended_buyer_can_still_view_profile(client, db):
    buyer = make_buyer(db, status=BuyerStatus.SUSPENDED)

    response = client.get("/api/v1/buyer/profile", headers=_auth_headers(buyer.user))

    assert response.status_code == 200


def test_admin_endpoints_require_admin_role(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/admin/buyers", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_admin_can_list_and_suspend_buyers(client, db):
    admin = make_user(db, UserRole.ADMIN)
    buyer = make_buyer(db, company_name="Needs Review")
    headers = _auth_headers(admin)

    listing = client.get("/api/v1/admin/buyers", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    assert "pages" in listing.json()

    suspend = client.patch(
        f"/api/v1/admin/buyers/{buyer.id}/status",
        json={"status": "SUSPENDED", "note": "Test suspend"},
        headers=headers,
    )
    assert suspend.status_code == 200
    assert suspend.json()["status"] == "SUSPENDED"
