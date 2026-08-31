"""support_sla_check_job — escalates overdue tickets (Phase 14 spec §48-49).
DB required."""

from datetime import UTC, datetime, timedelta

from app.models.enums import NotificationType, SupportTicketPriority, UserRole
from app.repositories.notification_repository import NotificationRepository
from app.workers.support_sla_worker import check_support_sla
from tests.factories import make_support_ticket, make_user


def test_overdue_normal_ticket_escalates_to_high(db):
    user = make_user(db, UserRole.BUYER)
    make_user(db, UserRole.ADMIN)
    db.commit()
    ticket = make_support_ticket(
        db,
        user,
        priority=SupportTicketPriority.NORMAL,
        sla_due_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db.commit()

    escalated = check_support_sla(db)

    assert any(t.id == ticket.id for t in escalated)
    db.refresh(ticket)
    assert ticket.priority == SupportTicketPriority.HIGH
    assert ticket.escalated_at is not None


def test_urgent_ticket_stays_urgent(db):
    user = make_user(db, UserRole.BUYER)
    make_user(db, UserRole.ADMIN)
    db.commit()
    ticket = make_support_ticket(
        db,
        user,
        priority=SupportTicketPriority.URGENT,
        sla_due_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db.commit()

    check_support_sla(db)

    db.refresh(ticket)
    assert ticket.priority == SupportTicketPriority.URGENT


def test_ticket_within_sla_is_not_escalated(db):
    user = make_user(db, UserRole.BUYER)
    make_user(db, UserRole.ADMIN)
    db.commit()
    ticket = make_support_ticket(
        db,
        user,
        priority=SupportTicketPriority.NORMAL,
        sla_due_at=datetime.now(UTC) + timedelta(hours=1),
    )
    db.commit()

    escalated = check_support_sla(db)

    assert all(t.id != ticket.id for t in escalated)


def test_already_escalated_ticket_is_not_escalated_twice(db):
    user = make_user(db, UserRole.BUYER)
    make_user(db, UserRole.ADMIN)
    db.commit()
    ticket = make_support_ticket(
        db,
        user,
        priority=SupportTicketPriority.NORMAL,
        sla_due_at=datetime.now(UTC) - timedelta(minutes=1),
        escalated_at=datetime.now(UTC) - timedelta(minutes=30),
    )
    db.commit()

    escalated = check_support_sla(db)

    assert all(t.id != ticket.id for t in escalated)


def test_every_active_admin_is_notified(db):
    user = make_user(db, UserRole.BUYER)
    admin_a = make_user(db, UserRole.ADMIN)
    admin_b = make_user(db, UserRole.ADMIN)
    db.commit()
    make_support_ticket(
        db,
        user,
        priority=SupportTicketPriority.NORMAL,
        sla_due_at=datetime.now(UTC) - timedelta(minutes=1),
    )
    db.commit()

    check_support_sla(db)

    for admin in (admin_a, admin_b):
        notifications, _ = NotificationRepository(db).list_for_user_paginated(
            admin.id, page=1, page_size=20
        )
        assert any(n.type == NotificationType.SYSTEM_ALERT for n in notifications)
