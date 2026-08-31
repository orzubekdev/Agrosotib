"""Notification center CRUD + read-state (Phase 9 spec §23-26, tests
#14-17, #21 duplicate prevention via preference gating). DB required."""

import pytest

from app.core.exceptions import NotificationNotFoundError
from app.models.enums import NotificationType, UserRole
from app.services.notification_service import NotificationService
from tests.factories import make_buyer, make_notification, make_user


def test_create_inserts_unread_notification(db):
    buyer = make_buyer(db)
    service = NotificationService(db)
    notification = service.create(buyer.user_id, NotificationType.ORDER_CREATED, "Title", "Body")
    assert notification.is_read is False
    assert notification.read_at is None


def test_list_for_user_filters_by_is_read(db):
    buyer = make_buyer(db)
    make_notification(db, buyer.user, title="A")
    read_one = make_notification(db, buyer.user, title="B", is_read=True)

    service = NotificationService(db)
    unread = service.list_for_user(buyer.user_id, is_read=False, type=None, page=1, page_size=20)
    assert unread.total == 1
    assert unread.items[0].title == "A"
    assert read_one.title == "B"


def test_unread_count(db):
    buyer = make_buyer(db)
    make_notification(db, buyer.user)
    make_notification(db, buyer.user)
    make_notification(db, buyer.user, is_read=True)

    assert NotificationService(db).get_unread_count(buyer.user_id) == 2


def test_mark_read_sets_flag_and_timestamp(db):
    buyer = make_buyer(db)
    notification = make_notification(db, buyer.user)
    service = NotificationService(db)

    result = service.mark_read(buyer.user_id, notification.id)

    assert result.is_read is True
    assert result.read_at is not None


def test_mark_read_on_someone_elses_notification_raises_not_found(db):
    owner = make_buyer(db)
    intruder = make_buyer(db)
    notification = make_notification(db, owner.user)

    with pytest.raises(NotificationNotFoundError):
        NotificationService(db).mark_read(intruder.user_id, notification.id)


def test_mark_all_read_only_touches_own_notifications(db):
    buyer = make_buyer(db)
    other = make_buyer(db)
    make_notification(db, buyer.user)
    make_notification(db, buyer.user)
    make_notification(db, other.user)

    count = NotificationService(db).mark_all_read(buyer.user_id)

    assert count == 2
    assert NotificationService(db).get_unread_count(buyer.user_id) == 0
    assert NotificationService(db).get_unread_count(other.user_id) == 1


def test_delete_removes_notification(db):
    buyer = make_buyer(db)
    notification = make_notification(db, buyer.user)
    service = NotificationService(db)

    service.delete(buyer.user_id, notification.id)

    with pytest.raises(NotificationNotFoundError):
        service.mark_read(buyer.user_id, notification.id)


def test_send_to_user_respects_in_app_opt_out(db):
    buyer = make_buyer(db)
    service = NotificationService(db)
    service.preferences.get_or_create(buyer.user_id)
    prefs = service.preferences.get_by_user_id(buyer.user_id)
    prefs.in_app = False
    db.flush()

    result = service.send_to_user(buyer.user_id, NotificationType.ORDER_CREATED, "T", "B")

    assert result is None
    assert service.get_unread_count(buyer.user_id) == 0


def test_send_to_role_notifies_every_active_user_of_that_role(db):
    admin_a = make_user(db, UserRole.ADMIN)
    admin_b = make_user(db, UserRole.ADMIN)
    make_buyer(db)  # different role — must not receive it

    service = NotificationService(db)
    sent = service.send_to_role(UserRole.ADMIN, NotificationType.DELIVERY_DELAY_WARNING, "T", "B")

    assert {n.user_id for n in sent} == {admin_a.id, admin_b.id}
