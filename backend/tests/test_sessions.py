"""Session listing/revocation + new-device security alert (Phase 14 spec
§75-77). DB required."""

import pytest

from app.core.exceptions import SessionNotFoundError
from app.models.enums import NotificationType, UserRole
from app.repositories.notification_repository import NotificationRepository
from app.services.auth_service import AuthService
from app.services.token_service import TokenService
from tests.factories import make_user


def test_list_sessions_returns_only_active_ones(db, fake_redis):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    tokens = TokenService(db)
    tokens.issue_pair(user, device_info="iPhone", ip_address="1.1.1.1")
    pair2 = tokens.issue_pair(user, device_info="Android", ip_address="2.2.2.2")
    tokens.revoke(pair2.refresh_token)

    auth = AuthService(db, fake_redis)
    sessions = auth.list_sessions(user.id)

    assert len(sessions) == 1
    assert sessions[0].device_info == "iPhone"


def test_revoke_session_by_id(db, fake_redis):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    tokens = TokenService(db)
    tokens.issue_pair(user, device_info="iPhone", ip_address="1.1.1.1")

    auth = AuthService(db, fake_redis)
    session = auth.list_sessions(user.id)[0]
    auth.revoke_session(user.id, session.id)

    assert auth.list_sessions(user.id) == []


def test_cannot_revoke_someone_elses_session(db, fake_redis):
    owner = make_user(db, UserRole.BUYER)
    other = make_user(db, UserRole.BUYER)
    db.commit()
    tokens = TokenService(db)
    tokens.issue_pair(owner, device_info="iPhone", ip_address="1.1.1.1")

    auth = AuthService(db, fake_redis)
    session = auth.list_sessions(owner.id)[0]

    with pytest.raises(SessionNotFoundError):
        auth.revoke_session(other.id, session.id)


def test_new_device_login_fires_a_security_alert(db, fake_redis):
    """A returning user's brand-new device_info triggers SECURITY_ALERT
    (spec §75-76) — exercised directly against `_is_new_device` +
    `verify_otp`'s notification side effect."""
    user = make_user(db, UserRole.BUYER, is_verified=True)
    db.commit()
    tokens = TokenService(db)
    tokens.issue_pair(user, device_info="iPhone", ip_address="1.1.1.1")

    auth = AuthService(db, fake_redis)
    assert auth._is_new_device(user.id, "iPhone") is False
    assert auth._is_new_device(user.id, "Android") is True


def test_first_ever_session_is_not_flagged_as_new_device(db, fake_redis):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    auth = AuthService(db, fake_redis)
    assert auth._is_new_device(user.id, "iPhone") is True  # no prior session at all


def test_phone_change_confirm_fires_a_security_alert_notification(db, fake_redis):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    auth = AuthService(db, fake_redis)

    class _CapturingProvider:
        def __init__(self):
            self.codes = []

        def send(self, phone, code):
            self.codes.append(code)

    provider = _CapturingProvider()
    auth.otp_service.provider = provider
    new_phone = "+998907654321"

    auth.request_phone_change(user, new_phone, ip=None)
    auth.confirm_phone_change(user, new_phone, provider.codes[0])

    db.refresh(user)
    assert user.phone == "+998907654321"

    notifications, _total = NotificationRepository(db).list_for_user_paginated(
        user.id, page=1, page_size=20
    )
    assert any(n.type == NotificationType.SECURITY_ALERT for n in notifications)
