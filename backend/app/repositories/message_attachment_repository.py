import uuid

from sqlalchemy import select

from app.models.message_attachment import MessageAttachment
from app.repositories.base import BaseRepository


class MessageAttachmentRepository(BaseRepository[MessageAttachment]):
    model = MessageAttachment

    def list_for_message(self, message_id: uuid.UUID) -> list[MessageAttachment]:
        return list(
            self.db.scalars(
                select(MessageAttachment).where(MessageAttachment.message_id == message_id)
            )
        )
