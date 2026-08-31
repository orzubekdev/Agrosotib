import uuid

from sqlalchemy import select

from app.models.support_ticket_note import SupportTicketNote
from app.repositories.base import BaseRepository


class SupportTicketNoteRepository(BaseRepository[SupportTicketNote]):
    model = SupportTicketNote

    def list_for_ticket(self, ticket_id: uuid.UUID) -> list[SupportTicketNote]:
        return list(
            self.db.scalars(
                select(SupportTicketNote)
                .where(SupportTicketNote.ticket_id == ticket_id)
                .order_by(SupportTicketNote.created_at)
            )
        )
