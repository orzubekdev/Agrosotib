"""Order-scoped event catch-up + admin realtime dashboard HTTP layer
(Phase 9 spec §48-49, §55, tests #9 buyer order event via catch-up, #29 IDOR,
#30 admin realtime access). DB required."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import OrderStatus, UserRole
from app.services.order_status_service import OrderStatusService
from tests.factories import make_address, make_buyer, make_farmer, make_order, make_user


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def test_order_events_requires_authentication(client):
    response = client.get("/api/v1/orders/00000000-0000-0000-0000-000000000000/events")
    assert response.status_code == 401


def test_buyer_sees_own_order_events(client, db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    db.commit()

    response = client.get(f"/api/v1/orders/{order.id}/events", headers=_auth_headers(buyer.user))
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["event_type"] == "ORDER_CONFIRMED"


def test_unrelated_buyer_cannot_see_order_events(client, db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    db.commit()

    intruder = make_buyer(db)
    response = client.get(f"/api/v1/orders/{order.id}/events", headers=_auth_headers(intruder.user))
    assert response.status_code == 403


# Phase 25: /admin/realtime is a driver-dispatch monitoring dashboard, gated
# off by default (DRIVER_LOGISTICS_ENABLED=false) — these two tests need the
# flag on to reach the endpoint at all.
@pytest.mark.usefixtures("driver_logistics_enabled")
def test_admin_realtime_requires_admin_role(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/admin/realtime", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


@pytest.mark.usefixtures("driver_logistics_enabled")
def test_admin_realtime_summary_shape(client, db):
    admin = make_user(db, UserRole.ADMIN)
    response = client.get("/api/v1/admin/realtime", headers=_auth_headers(admin))
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {
        "active_orders",
        "active_deliveries",
        "drivers_online",
        "drivers_busy",
        "searching_deliveries",
        "failed_events",
    }
