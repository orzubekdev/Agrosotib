"""Admin login/refresh/logout + brute-force lockout (Phase 11 spec §1, §66,
tests #1). DB (+fake Redis) required."""

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    AdminAccountLockedError,
    AdminAuthError,
    AdminLoginRateLimitError,
    InvalidRefreshTokenError,
)
from app.models.enums import AdminRoleName
from app.services.admin_auth_service import AdminAuthService
from tests.factories import make_admin_user


def test_login_succeeds_with_correct_password(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    pair, resolved = AdminAuthService(db, fake_redis).login(
        admin_user.email, "Correct1!", ip="127.0.0.1", device_info="pytest"
    )
    assert resolved.id == admin_user.id
    assert pair.access_token
    assert pair.refresh_token


def test_login_fails_with_wrong_password(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    with pytest.raises(AdminAuthError):
        AdminAuthService(db, fake_redis).login(
            admin_user.email, "wrong", ip="127.0.0.1", device_info="pytest"
        )


def test_login_fails_for_unknown_email(db, fake_redis):
    with pytest.raises(AdminAuthError):
        AdminAuthService(db, fake_redis).login(
            "nobody@test.local", "whatever", ip="127.0.0.1", device_info="pytest"
        )


def test_account_locks_after_max_failed_attempts(db, fake_redis):
    """A different IP per attempt keeps the (IP+email) rate limiter out of
    the way — this test is specifically about the account-level lockout
    counter, which is keyed by the admin account alone."""
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    service = AdminAuthService(db, fake_redis)
    max_attempts = get_settings().admin_login_max_failed_attempts

    for i in range(max_attempts):
        with pytest.raises(AdminAuthError):
            service.login(admin_user.email, "wrong", ip=f"127.0.0.{i}", device_info="pytest")

    with pytest.raises(AdminAccountLockedError):
        service.login(admin_user.email, "Correct1!", ip="127.0.0.99", device_info="pytest")


def test_login_is_rate_limited_per_ip_and_email(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    service = AdminAuthService(db, fake_redis)
    limit = get_settings().admin_login_rate_limit_per_minute

    for _ in range(limit):
        try:
            service.login(admin_user.email, "wrong-again", ip="10.0.0.1", device_info="pytest")
        except AdminAuthError:
            pass

    with pytest.raises(AdminLoginRateLimitError):
        service.login(admin_user.email, "Correct1!", ip="10.0.0.1", device_info="pytest")


def test_refresh_rotates_the_token_and_revokes_the_old_one(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    service = AdminAuthService(db, fake_redis)
    pair, _ = service.login(admin_user.email, "Correct1!", ip="127.0.0.1", device_info="pytest")

    new_pair, resolved = service.refresh(pair.refresh_token, ip="127.0.0.1", device_info="pytest")
    assert resolved.id == admin_user.id
    assert new_pair.refresh_token != pair.refresh_token

    with pytest.raises(InvalidRefreshTokenError):
        service.refresh(pair.refresh_token, ip="127.0.0.1", device_info="pytest")


def test_logout_revokes_the_refresh_token(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    service = AdminAuthService(db, fake_redis)
    pair, _ = service.login(admin_user.email, "Correct1!", ip="127.0.0.1", device_info="pytest")

    service.logout(pair.refresh_token)

    with pytest.raises(InvalidRefreshTokenError):
        service.refresh(pair.refresh_token, ip="127.0.0.1", device_info="pytest")


def test_successful_login_resets_failed_attempts(db, fake_redis):
    admin_user = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN, password="Correct1!")
    db.commit()
    service = AdminAuthService(db, fake_redis)

    for _ in range(2):
        with pytest.raises(AdminAuthError):
            service.login(admin_user.email, "wrong", ip="127.0.0.1", device_info="pytest")

    service.login(admin_user.email, "Correct1!", ip="127.0.0.1", device_info="pytest")
    db.refresh(admin_user)
    assert admin_user.failed_login_attempts == 0
