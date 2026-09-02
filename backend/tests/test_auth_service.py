"""End-to-end AuthService flow against a real Postgres (the `db` fixture) —
Redis is faked (fake_redis), so the only external dependency these tests
need is `docker compose up -d postgres` (see backend/tests/conftest.py)."""

import pytest
from sqlalchemy import select

from app.core.exceptions import (
    AccountDisabledError,
    InvalidRefreshTokenError,
    InvalidRoleError,
)
from app.models.buyer import BuyerProfile
from app.models.driver import DriverProfile
from app.models.enums import BusinessType, UserRole
from app.models.farmer import SellerProfile
from app.models.refresh_token import RefreshToken
from app.schemas.auth import SelectRoleRequest
from app.services.auth_service import AuthService


class RecordingOtpProvider:
    def __init__(self):
        self.codes: dict[str, str] = {}

    def send(self, phone: str, code: str) -> None:
        self.codes[phone] = code


@pytest.fixture
def auth(db, fake_redis) -> AuthService:
    service = AuthService(db, fake_redis)
    service.otp_service.provider = RecordingOtpProvider()
    return service


def _verify(auth: AuthService, phone: str):
    auth.send_otp(phone, ip="127.0.0.1")
    code = auth.otp_service.provider.codes[phone]
    return auth.verify_otp(phone, code, device_info="pytest", ip="127.0.0.1")


def test_new_user_is_created_with_no_role(auth: AuthService):
    result = _verify(auth, "+998901000001")

    assert result.is_new_user is True
    assert result.user.role is None
    assert result.user.is_verified is True
    assert result.tokens.access_token


def test_existing_user_logs_in_without_duplicating(auth: AuthService):
    first = _verify(auth, "+998901000002")
    second = _verify(auth, "+998901000002")

    assert first.user.id == second.user.id
    assert second.is_new_user is False


def test_disabled_user_cannot_login(auth: AuthService, db):
    result = _verify(auth, "+998901000003")
    result.user.is_active = False
    db.commit()

    with pytest.raises(AccountDisabledError):
        _verify(auth, "+998901000003")


def test_select_role_farmer_creates_profile(auth: AuthService, db):
    result = _verify(auth, "+998901000004")
    auth.select_role(
        result.user, SelectRoleRequest(role=UserRole.SELLER, business_name="Test Farm")
    )

    profile = db.scalars(
        select(SellerProfile).where(SellerProfile.user_id == result.user.id)
    ).first()
    assert profile is not None
    assert profile.business_name == "Test Farm"
    assert result.user.role == UserRole.SELLER


def test_select_role_buyer_creates_profile(auth: AuthService, db):
    result = _verify(auth, "+998901000005")
    auth.select_role(
        result.user,
        SelectRoleRequest(
            role=UserRole.BUYER, company_name="Test Cafe", business_type=BusinessType.CAFE
        ),
    )

    profile = db.scalars(select(BuyerProfile).where(BuyerProfile.user_id == result.user.id)).first()
    assert profile is not None
    assert profile.business_type == BusinessType.CAFE


# Phase 25: SelectRoleRequest rejects DRIVER while the flag is off
# (default) — this test is about the driver-profile-creation side effect,
# so it needs the flag on to get past validation.
@pytest.mark.usefixtures("driver_logistics_enabled")
def test_select_role_driver_creates_profile(auth: AuthService, db):
    result = _verify(auth, "+998901000006")
    auth.select_role(
        result.user, SelectRoleRequest(role=UserRole.DRIVER, license_number="AB1234567")
    )

    profile = db.scalars(
        select(DriverProfile).where(DriverProfile.user_id == result.user.id)
    ).first()
    assert profile is not None


def test_select_role_twice_is_rejected(auth: AuthService):
    result = _verify(auth, "+998901000007")
    auth.select_role(
        result.user,
        SelectRoleRequest(role=UserRole.BUYER, company_name="A", business_type=BusinessType.SHOP),
    )

    with pytest.raises(InvalidRoleError):
        auth.select_role(result.user, SelectRoleRequest(role=UserRole.SELLER, business_name="B"))


def test_admin_role_cannot_be_self_selected():
    with pytest.raises(ValueError):
        SelectRoleRequest(role=UserRole.ADMIN)


def test_refresh_rotates_the_token(auth: AuthService, db):
    result = _verify(auth, "+998901000008")
    old_refresh = result.tokens.refresh_token

    new_pair, user = auth.refresh(old_refresh, device_info="pytest", ip="127.0.0.1")

    assert new_pair.refresh_token != old_refresh
    assert user.id == result.user.id

    rows = list(db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)))
    assert len(rows) == 2
    assert sum(1 for r in rows if r.revoked_at is not None) == 1


def test_refresh_rejects_an_already_rotated_token(auth: AuthService):
    result = _verify(auth, "+998901000009")
    old_refresh = result.tokens.refresh_token
    auth.refresh(old_refresh, device_info="pytest", ip="127.0.0.1")

    with pytest.raises(InvalidRefreshTokenError):
        auth.refresh(old_refresh, device_info="pytest", ip="127.0.0.1")


def test_logout_revokes_the_refresh_token(auth: AuthService):
    result = _verify(auth, "+998901000010")

    auth.logout(result.tokens.refresh_token)

    with pytest.raises(InvalidRefreshTokenError):
        auth.refresh(result.tokens.refresh_token, device_info=None, ip=None)


def test_logout_all_revokes_every_session(auth: AuthService, db):
    result = _verify(auth, "+998901000011")
    # a second "device" logs in too
    auth.send_otp("+998901000011", ip="127.0.0.1")
    code = auth.otp_service.provider.codes["+998901000011"]
    auth.verify_otp("+998901000011", code, device_info="device-2", ip="10.0.0.1")

    count = auth.logout_all(result.user.id)

    assert count == 2
    active = list(
        db.scalars(
            select(RefreshToken).where(
                RefreshToken.user_id == result.user.id, RefreshToken.revoked_at.is_(None)
            )
        )
    )
    assert active == []
