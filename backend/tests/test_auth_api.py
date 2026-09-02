"""HTTP-level auth tests through FastAPI's TestClient — exercises routing,
request/response schemas, and the exception handlers in app/main.py, on top
of everything test_auth_service.py already covers at the service layer.
Needs Postgres (the `db` fixture); Redis is faked."""

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.core.redis import get_redis
from app.main import app


class RecordingOtpProvider:
    def __init__(self):
        self.codes: dict[str, str] = {}

    def send(self, phone: str, code: str) -> None:
        self.codes[phone] = code


@pytest.fixture
def otp_recorder(monkeypatch) -> RecordingOtpProvider:
    recorder = RecordingOtpProvider()
    monkeypatch.setattr("app.services.otp_service.get_otp_provider", lambda name: recorder)
    return recorder


@pytest.fixture
def client(db, fake_redis, otp_recorder):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_redis] = lambda: fake_redis
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _verify_otp(client: TestClient, otp_recorder: RecordingOtpProvider, phone: str) -> dict:
    client.post("/api/v1/auth/send-otp", json={"phone": phone})
    code = otp_recorder.codes[phone]
    response = client.post("/api/v1/auth/verify-otp", json={"phone": phone, "code": code})
    assert response.status_code == 200, response.text
    return response.json()


def test_send_otp_success_response_never_contains_the_code(client, otp_recorder):
    response = client.post("/api/v1/auth/send-otp", json={"phone": "+998901111001"})

    assert response.status_code == 200
    body = response.json()
    assert body == {"success": True, "message": "OTP sent"}
    assert "+998901111001" in otp_recorder.codes  # it *was* generated — just not returned


def test_send_otp_invalid_phone_is_rejected(client):
    response = client.post("/api/v1/auth/send-otp", json={"phone": "not-a-phone"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PHONE"


def test_verify_otp_new_user_flow(client, otp_recorder):
    body = _verify_otp(client, otp_recorder, "+998901111002")

    assert body["is_new_user"] is True
    assert body["user"]["role"] is None
    assert body["token_type"] == "bearer"
    assert body["expires_in"] > 0
    assert body["access_token"] and body["refresh_token"]


def test_verify_otp_wrong_code_is_rejected(client, otp_recorder):
    client.post("/api/v1/auth/send-otp", json={"phone": "+998901111003"})

    response = client.post(
        "/api/v1/auth/verify-otp", json={"phone": "+998901111003", "code": "000000"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_OTP"


def test_me_requires_authentication(client):
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_me_returns_current_user(client, otp_recorder):
    tokens = _verify_otp(client, otp_recorder, "+998901111004")

    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    )

    assert response.status_code == 200
    assert response.json()["phone"] == "+998901111004"


def test_select_role_then_me_reflects_it(client, otp_recorder):
    tokens = _verify_otp(client, otp_recorder, "+998901111005")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = client.post(
        "/api/v1/auth/select-role",
        json={"role": "SELLER", "business_name": "Farm LLC"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["role"] == "SELLER"

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.json()["role"] == "SELLER"


def test_select_role_admin_is_rejected(client, otp_recorder):
    tokens = _verify_otp(client, otp_recorder, "+998901111006")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = client.post("/api/v1/auth/select-role", json={"role": "ADMIN"}, headers=headers)
    assert response.status_code == 422  # rejected by SelectRoleRequest's own validator


def test_refresh_rotates_and_old_token_stops_working(client, otp_recorder):
    tokens = _verify_otp(client, otp_recorder, "+998901111007")

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != tokens["refresh_token"]

    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "INVALID_REFRESH_TOKEN"


def test_logout_revokes_the_session(client, otp_recorder):
    tokens = _verify_otp(client, otp_recorder, "+998901111008")

    logout = client.post("/api/v1/auth/logout", json={"refresh_token": tokens["refresh_token"]})
    assert logout.status_code == 200

    refresh_after_logout = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_after_logout.status_code == 401


def test_logout_all_revokes_every_session(client, otp_recorder):
    tokens = _verify_otp(client, otp_recorder, "+998901111009")
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    response = client.post("/api/v1/auth/logout-all", headers=headers)
    assert response.status_code == 200
    assert response.json()["revoked_count"] == 1

    refresh_after = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refresh_after.status_code == 401


def test_roles_endpoint_is_public_and_excludes_admin(client):
    # Phase 25: DRIVER is excluded from the default (flag-off) response —
    # see test_phase25_driver_dormancy.py for the flag-on/off coverage of
    # this endpoint specifically.
    response = client.get("/api/v1/auth/roles")
    assert response.status_code == 200
    assert set(response.json()["roles"]) == {"SELLER", "BUYER"}
