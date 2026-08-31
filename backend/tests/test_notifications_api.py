"""HTTP layer: notification center, preferences, device registry (Phase 9
spec §25-33, tests #14-20, #28 rate limiting). DB (+fake Redis for the
mark-all-read rate limit) required."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import create_access_token
from app.main import app
from tests.factories import make_buyer, make_notification


@pytest.fixture
def client(db, fake_redis):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _auth_headers(user) -> dict:
    token = create_access_token(user.id, user.role.value if user.role else None)
    return {"Authorization": f"Bearer {token.token}"}


def test_list_notifications_requires_auth(client):
    assert client.get("/api/v1/notifications").status_code == 401


def test_list_and_unread_count(client, db):
    buyer = make_buyer(db)
    make_notification(db, buyer.user)
    make_notification(db, buyer.user)
    db.commit()

    headers = _auth_headers(buyer.user)
    listing = client.get("/api/v1/notifications", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["total"] == 2

    count = client.get("/api/v1/notifications/unread-count", headers=headers)
    assert count.json() == {"count": 2}


def test_mark_read_then_unread_count_drops(client, db):
    buyer = make_buyer(db)
    notification = make_notification(db, buyer.user)
    db.commit()
    headers = _auth_headers(buyer.user)

    response = client.post(f"/api/v1/notifications/{notification.id}/read", headers=headers)
    assert response.status_code == 200
    assert response.json()["is_read"] is True

    count = client.get("/api/v1/notifications/unread-count", headers=headers)
    assert count.json() == {"count": 0}


def test_cannot_mark_read_someone_elses_notification(client, db):
    owner = make_buyer(db)
    intruder = make_buyer(db)
    notification = make_notification(db, owner.user)
    db.commit()

    response = client.post(
        f"/api/v1/notifications/{notification.id}/read", headers=_auth_headers(intruder.user)
    )
    assert response.status_code == 404


def test_read_all_is_rate_limited(client, db):
    buyer = make_buyer(db)
    db.commit()
    headers = _auth_headers(buyer.user)
    limit = get_settings().notification_mark_all_rate_limit_per_minute

    for _ in range(limit):
        response = client.post("/api/v1/notifications/read-all", headers=headers)
        assert response.status_code == 200

    over_limit = client.post("/api/v1/notifications/read-all", headers=headers)
    assert over_limit.status_code == 429


def test_read_all_and_delete(client, db):
    buyer = make_buyer(db)
    n1 = make_notification(db, buyer.user)
    make_notification(db, buyer.user)
    db.commit()
    headers = _auth_headers(buyer.user)

    assert client.post("/api/v1/notifications/read-all", headers=headers).status_code == 200
    assert client.get("/api/v1/notifications/unread-count", headers=headers).json()["count"] == 0

    delete_response = client.delete(f"/api/v1/notifications/{n1.id}", headers=headers)
    assert delete_response.status_code == 200


def test_preferences_default_then_update(client, db):
    buyer = make_buyer(db)
    headers = _auth_headers(buyer.user)

    defaults = client.get("/api/v1/notification-preferences", headers=headers)
    assert defaults.status_code == 200
    assert defaults.json() == {
        "in_app": True,
        "push": True,
        "sms": False,
        "email": True,
        "telegram": False,
    }

    updated = client.put("/api/v1/notification-preferences", json={"sms": True}, headers=headers)
    assert updated.status_code == 200
    assert updated.json()["sms"] is True
    assert updated.json()["push"] is True  # untouched by the partial update


def test_device_register_list_revoke(client, db):
    buyer = make_buyer(db)
    headers = _auth_headers(buyer.user)

    register = client.post(
        "/api/v1/devices",
        json={"device_token": "tok-1", "platform": "WEB"},
        headers=headers,
    )
    assert register.status_code == 201
    device_id = register.json()["id"]

    listing = client.get("/api/v1/devices", headers=headers)
    assert len(listing.json()) == 1

    revoke = client.delete(f"/api/v1/devices/{device_id}", headers=headers)
    assert revoke.status_code == 200
    assert client.get("/api/v1/devices", headers=headers).json() == []
