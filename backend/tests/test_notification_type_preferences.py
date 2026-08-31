"""Per-type notification preference overrides (Phase 14 spec §29-31). DB
required."""

import pytest

from app.core.exceptions import CriticalNotificationTypeError
from app.models.enums import NotificationChannel, NotificationType, UserRole
from app.schemas.notification_type_preference import NotificationTypePreferenceUpdate
from app.services.notification_service import NotificationService
from tests.factories import make_notification_type_preference, make_user


def test_no_override_falls_back_to_global_default(db):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    service = NotificationService(db)

    # Global default push=True (Phase 9 default) with no per-type override.
    assert service.is_channel_enabled(
        user.id, NotificationType.NEW_CHAT_MESSAGE, NotificationChannel.PUSH
    )


def test_per_type_override_wins_over_global_default(db):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    service = NotificationService(db)

    service.set_type_preference(
        user.id,
        NotificationType.NEW_CHAT_MESSAGE,
        NotificationTypePreferenceUpdate(push_enabled=False),
    )

    assert (
        service.is_channel_enabled(
            user.id, NotificationType.NEW_CHAT_MESSAGE, NotificationChannel.PUSH
        )
        is False
    )
    # A different type is unaffected.
    assert service.is_channel_enabled(
        user.id, NotificationType.SUPPORT_REPLY, NotificationChannel.PUSH
    )


def test_critical_notification_type_cannot_be_disabled(db):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    service = NotificationService(db)

    with pytest.raises(CriticalNotificationTypeError):
        service.set_type_preference(
            user.id,
            NotificationType.PAYMENT_FAILED,
            NotificationTypePreferenceUpdate(push_enabled=False),
        )


def test_critical_notification_type_always_resolves_enabled(db):
    """Even if a row somehow exists with push_enabled=False (e.g. written
    before this rule existed), resolution still returns True (spec §31) —
    the guard is enforced at both the write and read layers."""
    user = make_user(db, UserRole.BUYER)
    db.commit()
    service = NotificationService(db)

    make_notification_type_preference(
        db, user, NotificationType.SECURITY_ALERT, push_enabled=False, email_enabled=False
    )
    db.commit()

    assert service.is_channel_enabled(
        user.id, NotificationType.SECURITY_ALERT, NotificationChannel.PUSH
    )


def test_list_type_preferences_returns_only_overridden_types(db):
    user = make_user(db, UserRole.BUYER)
    db.commit()
    service = NotificationService(db)
    service.set_type_preference(
        user.id,
        NotificationType.NEW_CHAT_MESSAGE,
        NotificationTypePreferenceUpdate(push_enabled=False),
    )

    prefs = service.list_type_preferences(user.id)

    assert len(prefs) == 1
    assert prefs[0].notification_type == NotificationType.NEW_CHAT_MESSAGE
