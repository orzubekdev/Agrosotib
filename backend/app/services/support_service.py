"""Support tickets (Phase 11 spec §49-53, Phase 14 spec §42-55). Ticket
metadata (category/subject/priority/status/assignment) still lives on
`SupportTicket`; the actual back-and-forth is now a `type=SUPPORT`
`Conversation` (see `docs/database.md` §17.5 for why `SupportTicketMessage`
was retired in favor of the unified `messages` table).
"""

import uuid
from datetime import UTC, datetime, timedelta

import redis
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import InvalidRoleError, SupportTicketNotFoundError
from app.models.conversation import Conversation, ConversationParticipant
from app.models.enums import (
    ConversationParticipantRole,
    ConversationStatus,
    ConversationType,
    NotificationType,
    SupportTicketPriority,
    SupportTicketStatus,
)
from app.models.support_ticket import SupportTicket
from app.models.support_ticket_note import SupportTicketNote
from app.models.user import User
from app.repositories.admin_rbac_repository import AdminUserRepository
from app.repositories.conversation_repository import (
    ConversationParticipantRepository,
    ConversationRepository,
    MessageRepository,
)
from app.repositories.support_repository import SupportTicketRepository
from app.repositories.support_ticket_note_repository import SupportTicketNoteRepository
from app.schemas.conversation import MessageCreate
from app.schemas.support import SupportTicketCreate
from app.services.conversation_service import ConversationService
from app.services.message_service import MessageService
from app.services.notification_service import NotificationService

_SLA_MINUTES_BY_PRIORITY = {
    SupportTicketPriority.URGENT: "support_sla_urgent_minutes",
    SupportTicketPriority.HIGH: "support_sla_high_minutes",
    SupportTicketPriority.NORMAL: "support_sla_normal_minutes",
    SupportTicketPriority.LOW: "support_sla_low_minutes",
}


class SupportService:
    def __init__(self, db: Session, redis_client: redis.Redis):
        self.db = db
        self.settings = get_settings()
        self.tickets = SupportTicketRepository(db)
        self.notes = SupportTicketNoteRepository(db)
        self.conversations = ConversationRepository(db)
        self.participants = ConversationParticipantRepository(db)
        self.messages_repo = MessageRepository(db)
        self.admin_users = AdminUserRepository(db)
        self.conversation_service = ConversationService(db)
        self.message_service = MessageService(db, redis_client)
        self.notifications = NotificationService(db)

    def _sla_due_at(self, priority: SupportTicketPriority, *, from_time: datetime) -> datetime:
        minutes = getattr(self.settings, _SLA_MINUTES_BY_PRIORITY[priority])
        return from_time + timedelta(minutes=minutes)

    def create(self, user: User, payload: SupportTicketCreate) -> SupportTicket:
        if user.role is None:
            raise InvalidRoleError("Select a role before opening a support ticket")

        now = datetime.now(UTC)
        conversation = Conversation(type=ConversationType.SUPPORT, status=ConversationStatus.ACTIVE)
        self.db.add(conversation)
        self.db.flush()
        self.db.add(
            ConversationParticipant(
                conversation_id=conversation.id,
                user_id=user.id,
                role=ConversationParticipantRole(user.role.value),
            )
        )

        ticket = SupportTicket(
            user_id=user.id,
            ticket_number=f"TKT-{uuid.uuid4().hex[:10].upper()}",
            category=payload.category,
            subject=payload.subject,
            description=payload.description,
            priority=payload.priority,
            conversation_id=conversation.id,
            sla_due_at=self._sla_due_at(payload.priority, from_time=now),
        )
        self.tickets.create(ticket)
        self.db.commit()
        self.db.refresh(ticket)

        self.message_service.send_system_message(
            conversation,
            sender_id=user.id,
            content=(
                f"Xabaringiz qabul qilindi. Ariza raqami: {ticket.ticket_number}. "
                "Tez orada javob beramiz."
            ),
        )
        return ticket

    def get_owned(self, ticket_id: uuid.UUID, user_id: uuid.UUID) -> SupportTicket:
        ticket = self.tickets.get_owned(ticket_id, user_id)
        if ticket is None:
            raise SupportTicketNotFoundError("Ticket not found")
        return ticket

    def list_for_user(
        self, user_id: uuid.UUID, *, page: int, page_size: int
    ) -> tuple[list[SupportTicket], int]:
        return self.tickets.list_for_user_paginated(user_id, page=page, page_size=page_size)

    def get_messages(self, ticket: SupportTicket, viewer: User):
        if ticket.conversation_id is None:
            return []
        conversation = self.conversation_service.get_owned(ticket.conversation_id, viewer)
        return self.message_service.list_messages(conversation, viewer, before=None, limit=200)

    def add_user_message(self, ticket: SupportTicket, user: User, message: str):
        conversation = self._get_conversation(ticket)
        result, _created = self.message_service.send(
            conversation, user, MessageCreate(content=message)
        )
        if ticket.status == SupportTicketStatus.RESOLVED:
            ticket.status = SupportTicketStatus.OPEN
            self.db.commit()
        return result

    def _get_conversation(self, ticket: SupportTicket) -> Conversation:
        if ticket.conversation_id is None:
            raise SupportTicketNotFoundError("This ticket has no conversation")
        conversation = self.conversations.get_with_participants(ticket.conversation_id)
        if conversation is None:
            raise SupportTicketNotFoundError("This ticket's conversation no longer exists")
        return conversation

    # -- admin ----------------------------------------------------------

    def admin_get(self, ticket_id: uuid.UUID) -> SupportTicket:
        ticket = self.tickets.get_with_detail(ticket_id)
        if ticket is None:
            raise SupportTicketNotFoundError("Ticket not found")
        return ticket

    def admin_get_messages(self, ticket: SupportTicket):
        if ticket.conversation_id is None:
            return []
        return self.message_service.messages.list_cursor(
            ticket.conversation_id, before=None, limit=200
        )

    def admin_list(
        self,
        *,
        status: SupportTicketStatus | None,
        priority: SupportTicketPriority | None,
        assigned_admin_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[SupportTicket], int]:
        return self.tickets.list_admin_paginated(
            status=status,
            priority=priority,
            assigned_admin_id=assigned_admin_id,
            page=page,
            page_size=page_size,
        )

    def _ensure_admin_participant(self, ticket: SupportTicket, admin_user_id: uuid.UUID) -> None:
        """The admin who replies (or is assigned) joins the ticket's
        conversation as its ADMIN participant — swapping out any previous
        admin, mirroring `ConversationService._sync_driver_participant`."""
        conversation = self._get_conversation(ticket)
        existing_admins = [
            p
            for p in self.participants.list_for_conversation(conversation.id)
            if p.role == ConversationParticipantRole.ADMIN
        ]
        if any(p.user_id == admin_user_id for p in existing_admins):
            return
        for stale in existing_admins:
            self.db.delete(stale)
        self.db.add(
            ConversationParticipant(
                conversation_id=conversation.id,
                user_id=admin_user_id,
                role=ConversationParticipantRole.ADMIN,
            )
        )
        self.db.commit()

    def admin_reply(self, ticket_id: uuid.UUID, admin_user_id: uuid.UUID, message: str):
        ticket = self.admin_get(ticket_id)
        self._ensure_admin_participant(ticket, admin_user_id)
        conversation = self._get_conversation(ticket)

        admin_user = self.db.get(User, admin_user_id)
        result, _created = self.message_service.send(
            conversation, admin_user, MessageCreate(content=message)
        )
        if ticket.status == SupportTicketStatus.OPEN:
            ticket.status = SupportTicketStatus.IN_PROGRESS
        self.notifications.create(
            ticket.user_id,
            NotificationType.SUPPORT_REPLY,
            "Qo'llab-quvvatlash javob berdi",
            f"So'rovingiz ({ticket.subject}) bo'yicha yangi javob keldi",
        )
        self.db.commit()
        return result

    def admin_set_status(self, ticket_id: uuid.UUID, status: SupportTicketStatus) -> SupportTicket:
        ticket = self.admin_get(ticket_id)
        ticket.status = status
        if status in (SupportTicketStatus.RESOLVED, SupportTicketStatus.CLOSED):
            if ticket.conversation_id is not None:
                conversation = self.conversations.get(ticket.conversation_id)
                if conversation is not None:
                    self.conversation_service.close(conversation)
        self.db.commit()
        return ticket

    def admin_set_priority(
        self, ticket_id: uuid.UUID, priority: SupportTicketPriority
    ) -> SupportTicket:
        ticket = self.admin_get(ticket_id)
        ticket.priority = priority
        # Re-baseline the SLA clock from now, not from the ticket's original
        # creation time — a priority change is a fresh commitment, not a
        # retroactive one (spec §48-49).
        ticket.sla_due_at = self._sla_due_at(priority, from_time=datetime.now(UTC))
        self.db.commit()
        return ticket

    def admin_assign(self, ticket_id: uuid.UUID, admin_user_id: uuid.UUID | None) -> SupportTicket:
        ticket = self.admin_get(ticket_id)
        ticket.assigned_admin_id = admin_user_id
        self.db.commit()
        if admin_user_id is not None:
            admin_user = self.admin_users.get(admin_user_id)
            if admin_user is not None:
                self._ensure_admin_participant(ticket, admin_user.user_id)
        return ticket

    def admin_add_note(self, ticket_id: uuid.UUID, admin_id: uuid.UUID, note: str):
        self.admin_get(ticket_id)  # 404s if unknown
        entry = SupportTicketNote(ticket_id=ticket_id, admin_id=admin_id, note=note)
        self.db.add(entry)
        self.db.commit()
        self.db.refresh(entry)
        return entry

    def admin_list_notes(self, ticket_id: uuid.UUID):
        self.admin_get(ticket_id)
        return self.notes.list_for_ticket(ticket_id)
