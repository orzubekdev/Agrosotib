"""HTTP-level driver endpoint tests — auth, RBAC, ownership/IDOR (Phase 8
spec §1, §66, tests #34-35). DB required."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from tests.factories import (
    make_available_driver,
    make_buyer,
    make_driver,
    make_farmer,
    make_vehicle,
)

# Phase 25: this whole file exercises the driver system end to end, so it
# opts into DRIVER_LOGISTICS_ENABLED=true (default is false) via the shared
# conftest.py fixture — see docs/PHASE_25_DRIVER_DORMANCY.md.
pytestmark = pytest.mark.usefixtures("driver_logistics_enabled")


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def test_driver_profile_requires_authentication(client):
    response = client.get("/api/v1/driver/profile")
    assert response.status_code == 401


def test_buyer_blocked_from_driver_profile(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/driver/profile", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_farmer_blocked_from_driver_offers(client, db):
    farmer = make_farmer(db)
    response = client.get("/api/v1/driver/offers", headers=_auth_headers(farmer.user))
    assert response.status_code == 403


def test_driver_can_read_own_profile(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/driver/profile", headers=_auth_headers(driver.user))
    assert response.status_code == 200
    assert response.json()["id"] == str(driver.id)


def test_driver_cannot_access_another_drivers_vehicle(client, db):
    driver_a = make_driver(db)
    driver_b = make_driver(db)
    vehicle = make_vehicle(db, driver_a)

    response = client.get(
        f"/api/v1/driver/vehicles/{vehicle.id}", headers=_auth_headers(driver_b.user)
    )
    assert response.status_code == 404


def test_driver_cannot_accept_another_drivers_offer(client, db):
    import uuid

    driver = make_driver(db)
    response = client.post(
        f"/api/v1/driver/offers/{uuid.uuid4()}/accept", headers=_auth_headers(driver.user)
    )
    assert response.status_code == 404


def test_pending_driver_cannot_go_available_over_http(client, db):
    driver = make_driver(db)  # PENDING verification by default
    response = client.post(
        "/api/v1/driver/status", json={"status": "AVAILABLE"}, headers=_auth_headers(driver.user)
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "DRIVER_NOT_APPROVED"


def test_admin_can_list_drivers(client, db):
    from app.models.enums import UserRole
    from tests.factories import make_user

    admin = make_user(db, UserRole.ADMIN)
    make_driver(db)

    response = client.get("/api/v1/admin/drivers", headers=_auth_headers(admin))
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_non_admin_blocked_from_admin_drivers(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/admin/drivers", headers=_auth_headers(driver.user))
    assert response.status_code == 403


def test_vehicle_crud_over_http(client, db):
    driver = make_available_driver(db)
    headers = _auth_headers(driver.user)

    create = client.post(
        "/api/v1/driver/vehicles",
        json={"vehicle_type": "TRUCK", "plate_number": "01B555BB", "capacity_kg": 2000},
        headers=headers,
    )
    assert create.status_code == 201, create.text
    vehicle_id = create.json()["id"]

    listing = client.get("/api/v1/driver/vehicles", headers=headers)
    assert listing.status_code == 200
    assert len(listing.json()) >= 1

    update = client.put(
        f"/api/v1/driver/vehicles/{vehicle_id}", json={"capacity_kg": 2500}, headers=headers
    )
    assert update.status_code == 200
    assert update.json()["capacity_kg"] == 2500.0
