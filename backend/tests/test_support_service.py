"""Support ticket lifecycle (Phase 11 spec §49-53, Phase 14 spec §42-55,
tests #21, #28-30). Messaging now goes through the ticket's own
`type=SUPPORT` conversation — see docs/database.md §17.5. DB required."""

from app.models.enums import AdminRoleName, SupportTicketPriority, SupportTicketStatus
from app.schemas.support import SupportTicketCreate
from app.services.support_service import SupportService
from tests.factories import make_admin_user, make_buyer


def test_create_ticket_defaults_to_open_normal_priority(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    ticket = SupportService(db, fake_redis).create(
        buyer.user,
        SupportTicketCreate(category="ORDER", subject="Where is my order", description="..."),
    )
    assert ticket.status == SupportTicketStatus.OPEN
    assert ticket.priority == SupportTicketPriority.NORMAL


def test_create_ticket_assigns_a_ticket_number(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    ticket = SupportService(db, fake_redis).create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    assert ticket.ticket_number.startswith("TKT-")


def test_create_ticket_sets_conversation_and_sla_due_at(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    ticket = SupportService(db, fake_redis).create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    assert ticket.conversation_id is not None
    assert ticket.sla_due_at is not None


def test_create_ticket_writes_a_system_acknowledgement_message(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    messages = service.get_messages(ticket, buyer.user)
    assert len(messages) == 1
    assert ticket.ticket_number in messages[0].content


def test_admin_reply_moves_open_ticket_to_in_progress(db, fake_redis):
    buyer = make_buyer(db)
    admin = make_admin_user(db, role_name=AdminRoleName.SUPPORT_MANAGER)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    service.admin_reply(ticket.id, admin.id, "We're looking into it")
    db.refresh(ticket)
    assert ticket.status == SupportTicketStatus.IN_PROGRESS


def test_admin_reply_joins_the_conversation_as_admin_participant(db, fake_redis):
    buyer = make_buyer(db)
    admin = make_admin_user(db, role_name=AdminRoleName.SUPPORT_MANAGER)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    service.admin_reply(ticket.id, admin.id, "We're looking into it")

    from app.models.enums import ConversationParticipantRole
    from app.repositories.conversation_repository import ConversationParticipantRepository

    participants = ConversationParticipantRepository(db).list_for_conversation(
        ticket.conversation_id
    )
    admin_participants = [p for p in participants if p.role == ConversationParticipantRole.ADMIN]
    assert len(admin_participants) == 1
    assert admin_participants[0].user_id == admin.user_id


def test_user_reply_reopens_a_resolved_ticket(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    service.admin_set_status(ticket.id, SupportTicketStatus.RESOLVED)
    service.add_user_message(ticket, buyer.user, "Actually still broken")
    db.refresh(ticket)
    assert ticket.status == SupportTicketStatus.OPEN


def test_admin_assign_sets_the_assigned_admin(db, fake_redis):
    buyer = make_buyer(db)
    admin = make_admin_user(db, role_name=AdminRoleName.SUPPORT_MANAGER)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    updated = service.admin_assign(ticket.id, admin.id)
    assert updated.assigned_admin_id == admin.id


def test_admin_set_priority_updates_the_ticket_and_sla(db, fake_redis):
    buyer = make_buyer(db)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="PAYMENT", subject="Urgent", description="...")
    )
    original_sla = ticket.sla_due_at
    updated = service.admin_set_priority(ticket.id, SupportTicketPriority.URGENT)
    assert updated.priority == SupportTicketPriority.URGENT
    assert updated.sla_due_at != original_sla


def test_admin_set_status_resolved_closes_the_conversation(db, fake_redis):
    from app.models.enums import ConversationStatus

    buyer = make_buyer(db)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    service.admin_set_status(ticket.id, SupportTicketStatus.RESOLVED)
    conversation = service.conversations.get(ticket.conversation_id)
    assert conversation.status == ConversationStatus.CLOSED


def test_admin_add_note_is_not_returned_by_get_messages(db, fake_redis):
    """Internal notes must never leak into the message thread a user can
    see (spec §54-55) — they live in a wholly separate table/query path."""
    buyer = make_buyer(db)
    admin = make_admin_user(db, role_name=AdminRoleName.SUPPORT_MANAGER)
    db.commit()
    service = SupportService(db, fake_redis)
    ticket = service.create(
        buyer.user, SupportTicketCreate(category="ORDER", subject="Help", description="...")
    )
    service.admin_add_note(ticket.id, admin.id, "Suspicious account, watch closely")

    messages = service.get_messages(ticket, buyer.user)
    assert all("Suspicious" not in m.content for m in messages)
    notes = service.admin_list_notes(ticket.id)
    assert len(notes) == 1
    assert notes[0].note == "Suspicious account, watch closely"
