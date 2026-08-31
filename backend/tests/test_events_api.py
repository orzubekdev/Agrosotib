"""Global cursor event feed + admin dead-letter listing (Phase 9 spec §9,
§56, tests #6 failed event, #29 IDOR). DB required."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models.enums import OrderStatus, OutboxStatus, UserRole
from app.services.order_status_service import OrderStatusService
from tests.factories import (
    make_address,
    make_buyer,
    make_driver,
    make_farmer,
    make_order,
    make_outbox_event,
    make_user,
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


def test_events_feed_only_returns_my_own_orders(client, db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    my_order = make_order(db, buyer, farmer, pickup)
    OrderStatusService(db).transition(my_order, OrderStatus.CONFIRMED, changed_by_user_id=None)

    other_buyer = make_buyer(db)
    other_order = make_order(db, other_buyer, farmer, pickup)
    OrderStatusService(db).transition(other_order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    db.commit()

    response = client.get("/api/v1/events", headers=_auth_headers(buyer.user))
    assert response.status_code == 200
    order_ids = {e["order_id"] for e in response.json()}
    assert order_ids == {str(my_order.id)}


def test_events_feed_forbidden_for_driver_role(client, db):
    driver = make_driver(db)
    response = client.get("/api/v1/events", headers=_auth_headers(driver.user))
    assert response.status_code == 403


def test_admin_failed_events_requires_admin(client, db):
    buyer = make_buyer(db)
    response = client.get("/api/v1/admin/events/failed", headers=_auth_headers(buyer.user))
    assert response.status_code == 403


def test_admin_failed_events_lists_only_failed(client, db):
    admin = make_user(db, UserRole.ADMIN)
    make_outbox_event(db, status=OutboxStatus.FAILED)
    make_outbox_event(db, status=OutboxStatus.PENDING)
    db.commit()

    response = client.get("/api/v1/admin/events/failed", headers=_auth_headers(admin))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1
    assert body["items"][0]["status"] == "FAILED"
