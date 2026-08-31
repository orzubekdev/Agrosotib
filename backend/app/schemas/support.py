import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import SupportTicketCategory, SupportTicketPriority, SupportTicketStatus
from app.schemas.base import ORMBase
from app.schemas.conversation import MessageRead


class SupportTicketCreate(BaseModel):
    category: SupportTicketCategory
    subject: str = Field(..., min_length=3, max_length=255)
    description: str = Field(..., min_length=1, max_length=5000)
    priority: SupportTicketPriority = SupportTicketPriority.NORMAL


class SupportMessageCreate(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)


class SupportTicketStatusUpdate(BaseModel):
    status: SupportTicketStatus


class SupportTicketPriorityUpdate(BaseModel):
    priority: SupportTicketPriority


class SupportTicketAssignUpdate(BaseModel):
    admin_user_id: uuid.UUID | None = None


class SupportTicketNoteCreate(BaseModel):
    note: str = Field(..., min_length=1, max_length=5000)


class SupportTicketNoteRead(ORMBase):
    """Admin-only — never returned from a user-facing endpoint (spec
    §54-55). See `app/models/support_ticket_note.py` for why this is a
    wholly separate table rather than a flag on `Message`."""

    id: uuid.UUID
    admin_id: uuid.UUID | None
    note: str
    created_at: datetime


class SupportTicketRead(ORMBase):
    id: uuid.UUID
    user_id: uuid.UUID
    ticket_number: str
    category: SupportTicketCategory
    subject: str
    description: str
    priority: SupportTicketPriority
    status: SupportTicketStatus
    assigned_admin_id: uuid.UUID | None
    conversation_id: uuid.UUID | None
    sla_due_at: datetime | None
    escalated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class SupportTicketDetailRead(SupportTicketRead):
    messages: list[MessageRead]
