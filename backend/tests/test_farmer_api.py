"""HTTP-level farmer/admin endpoint tests — routing, role protection, and
response shapes on top of what the service-level tests already cover.
DB required (see tests/conftest.py)."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import UserRole
from tests.factories import make_buyer, make_driver, make_farm, make_farmer, make_user


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def test_farmer_endpoints_require_authentication(client):
    response = client.get("/api/v1/farmer/profile")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_non_farmer_is_blocked(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/farmer/profile", headers=_auth_headers(buyer.user))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_driver_is_blocked_from_farmer_endpoints(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/farmer/profile", headers=_auth_headers(driver.user))
    assert response.status_code == 403


def test_get_and_update_profile(client, db):
    farmer = make_farmer(db, business_name="Original Name")
    headers = _auth_headers(farmer.user)

    get_response = client.get("/api/v1/farmer/profile", headers=headers)
    assert get_response.status_code == 200
    assert get_response.json()["business_name"] == "Original Name"
    assert get_response.json()["phone"] == farmer.user.phone

    put_response = client.put(
        "/api/v1/farmer/profile", json={"business_name": "Updated Name"}, headers=headers
    )
    assert put_response.status_code == 200
    assert put_response.json()["business_name"] == "Updated Name"


def test_farm_crud_over_http(client, db):
    farmer = make_farmer(db)
    headers = _auth_headers(farmer.user)

    create = client.post(
        "/api/v1/farmer/farms",
        json={"name": "1-dala", "latitude": 41.31, "longitude": 69.24, "area_hectare": 5},
        headers=headers,
    )
    assert create.status_code == 201, create.text
    farm_id = create.json()["id"]

    listing = client.get("/api/v1/farmer/farms", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    detail = client.get(f"/api/v1/farmer/farms/{farm_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["name"] == "1-dala"

    updated = client.put(
        f"/api/v1/farmer/farms/{farm_id}", json={"name": "Renamed"}, headers=headers
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed"

    deleted = client.delete(f"/api/v1/farmer/farms/{farm_id}", headers=headers)
    assert deleted.status_code == 200

    gone = client.get(f"/api/v1/farmer/farms/{farm_id}", headers=headers)
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "FARM_NOT_FOUND"


def test_farm_invalid_location_over_http(client, db):
    farmer = make_farmer(db)
    response = client.post(
        "/api/v1/farmer/farms",
        json={"name": "Bad", "latitude": 999, "longitude": 69.24},
        headers=_auth_headers(farmer.user),
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_LOCATION"


def test_farm_ownership_over_http(client, db):
    farmer_a = make_farmer(db)
    farmer_b = make_farmer(db)
    farm = make_farm(db, farmer_a)

    response = client.get(f"/api/v1/farmer/farms/{farm.id}", headers=_auth_headers(farmer_b.user))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_dashboard_over_http(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/farmer/dashboard", headers=_auth_headers(farmer.user))

    assert response.status_code == 200
    body = response.json()
    assert body["total_products"] == 0
    assert "profile_completion_percentage" in body


def test_public_farmer_profile_over_http(client, db):
    farmer = make_farmer(db, business_name="Public Farm")

    response = client.get(f"/api/v1/farmers/{farmer.id}")

    assert response.status_code == 200
    assert response.json()["business_name"] == "Public Farm"
    assert "phone" not in response.json()


def test_admin_endpoints_require_admin_role(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/admin/farmers", headers=_auth_headers(farmer.user))
    assert response.status_code == 403


def test_admin_can_list_and_verify_farmers(client, db):
    admin = make_user(db, UserRole.ADMIN)
    farmer = make_farmer(db, business_name="Needs Approval")
    headers = _auth_headers(admin)

    listing = client.get("/api/v1/admin/farmers", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] >= 1
    assert "pages" in listing.json()

    verify = client.patch(
        f"/api/v1/admin/farmers/{farmer.id}/verification",
        json={"status": "APPROVED", "note": "Looks good"},
        headers=headers,
    )
    assert verify.status_code == 200
    assert verify.json()["verification_status"] == "APPROVED"

    suspend = client.patch(
        f"/api/v1/admin/farmers/{farmer.id}/status",
        json={"status": "SUSPENDED", "note": "Test suspend"},
        headers=headers,
    )
    assert suspend.status_code == 200
    assert suspend.json()["status"] == "SUSPENDED"
