"""Notification channel preferences — defaults + partial update (Phase 9
spec §27-28, test #18). DB required."""

from app.repositories.notification_repository import NotificationPreferenceRepository
from tests.factories import make_buyer


def test_defaults_match_spec(db):
    buyer = make_buyer(db)
    prefs = NotificationPreferenceRepository(db).get_or_create(buyer.user_id)

    assert prefs.in_app is True
    assert prefs.push is True
    assert prefs.sms is False
    assert prefs.email is True
    assert prefs.telegram is False


def test_get_or_create_is_idempotent(db):
    buyer = make_buyer(db)
    repo = NotificationPreferenceRepository(db)
    first = repo.get_or_create(buyer.user_id)
    second = repo.get_or_create(buyer.user_id)
    assert first.id == second.id


def test_partial_update_only_touches_named_fields(db):
    buyer = make_buyer(db)
    repo = NotificationPreferenceRepository(db)
    prefs = repo.get_or_create(buyer.user_id)

    repo.update(prefs, sms=True)

    assert prefs.sms is True
    assert prefs.push is True  # untouched
    assert prefs.email is True  # untouched
