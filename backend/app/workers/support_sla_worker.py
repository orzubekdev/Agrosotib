"""support_sla_check_job (Phase 14 spec §48-49) — a ticket still open past
its `sla_due_at` with no admin reply gets escalated one priority tier (or
straight to URGENT if already HIGH) and every admin with `support.manage`
is notified. Purely a priority bump + notification — it does not touch
`assigned_admin_id` (an unassigned overdue ticket is exactly the case an
admin should notice and pick up themselves)."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.enums import NotificationType, SupportTicketPriority, UserRole
from app.models.support_ticket import SupportTicket
from app.repositories.support_repository import SupportTicketRepository
from app.repositories.user_repository import UserRepository
from app.services.notification_service import NotificationService

_ESCALATE_TO = {
    SupportTicketPriority.LOW: SupportTicketPriority.NORMAL,
    SupportTicketPriority.NORMAL: SupportTicketPriority.HIGH,
    SupportTicketPriority.HIGH: SupportTicketPriority.URGENT,
    SupportTicketPriority.URGENT: SupportTicketPriority.URGENT,
}


def check_support_sla(db: Session) -> list[SupportTicket]:
    now = datetime.now(UTC)
    tickets = SupportTicketRepository(db).list_overdue_unescalated(now=now)
    notifications = NotificationService(db)
    admins = UserRepository(db).list_active_by_role(UserRole.ADMIN)

    for ticket in tickets:
        ticket.priority = _ESCALATE_TO[ticket.priority]
        ticket.escalated_at = now
        for admin in admins:
            notifications.create(
                admin.id,
                NotificationType.SYSTEM_ALERT,
                "Ariza SLA muddati o'tdi",
                f"{ticket.ticket_number} ({ticket.subject}) SLA muddatidan o'tdi — "
                f"ustuvorlik {ticket.priority.value} ga oshirildi",
                data={"ticket_id": str(ticket.id)},
            )

    db.commit()
    return tickets
