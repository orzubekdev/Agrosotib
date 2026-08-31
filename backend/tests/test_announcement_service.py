"""Admin announcements — creation + scheduled fan-out (Phase 14 spec §66-68).
DB required."""

from datetime import UTC, datetime, timedelta

from app.models.enums import AdminRoleName, AnnouncementTarget, NotificationType
from app.repositories.notification_repository import NotificationRepository
from app.schemas.announcement import AnnouncementCreate
from app.services.announcement_service import AnnouncementService
from tests.factories import make_admin_user, make_buyer, make_driver, make_farmer


def test_immediate_announcement_is_sent_to_its_target_audience(db):
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    db.commit()
    service = AnnouncementService(db)

    announcement = service.create(
        admin.id,
        AnnouncementCreate(
            title="Texnik ishlar", body="22:00-23:00", target=AnnouncementTarget.BUYERS
        ),
    )
    sent = service.send_due()

    assert any(a.id == announcement.id for a in sent)
    db.refresh(announcement)
    assert announcement.sent_at is not None

    buyer_notifications, _ = NotificationRepository(db).list_for_user_paginated(
        buyer.user_id, page=1, page_size=20
    )
    farmer_notifications, _ = NotificationRepository(db).list_for_user_paginated(
        farmer.user_id, page=1, page_size=20
    )
    assert any(n.type == NotificationType.SYSTEM_ANNOUNCEMENT for n in buyer_notifications)
    assert not any(n.type == NotificationType.SYSTEM_ANNOUNCEMENT for n in farmer_notifications)


def test_all_target_reaches_every_role(db):
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    driver = make_driver(db)
    db.commit()
    service = AnnouncementService(db)
    service.create(admin.id, AnnouncementCreate(title="T", body="B", target=AnnouncementTarget.ALL))

    service.send_due()

    for owner_user_id in (buyer.user_id, farmer.user_id, driver.user_id):
        notifications, _ = NotificationRepository(db).list_for_user_paginated(
            owner_user_id, page=1, page_size=20
        )
        assert any(n.type == NotificationType.SYSTEM_ANNOUNCEMENT for n in notifications)


def test_future_scheduled_announcement_is_not_sent_yet(db):
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    db.commit()
    service = AnnouncementService(db)
    announcement = service.create(
        admin.id,
        AnnouncementCreate(
            title="T",
            body="B",
            target=AnnouncementTarget.ALL,
            scheduled_at=datetime.now(UTC) + timedelta(days=1),
        ),
    )

    sent = service.send_due()

    assert all(a.id != announcement.id for a in sent)
    db.refresh(announcement)
    assert announcement.sent_at is None


def test_expired_announcement_is_never_sent(db):
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    db.commit()
    service = AnnouncementService(db)
    announcement = service.create(
        admin.id,
        AnnouncementCreate(
            title="T",
            body="B",
            target=AnnouncementTarget.ALL,
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        ),
    )

    sent = service.send_due()

    assert all(a.id != announcement.id for a in sent)


def test_a_re_run_does_not_double_send(db):
    """The sweep is idempotent — `sent_at` gates a re-run (spec §68)."""
    admin = make_admin_user(db, role_name=AdminRoleName.SUPER_ADMIN)
    make_buyer(db)
    db.commit()
    service = AnnouncementService(db)
    service.create(
        admin.id, AnnouncementCreate(title="T", body="B", target=AnnouncementTarget.BUYERS)
    )

    service.send_due()
    second_sweep = service.send_due()

    assert second_sweep == []
