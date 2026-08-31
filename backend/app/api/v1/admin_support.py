"""Support tickets — user-facing create/view/reply, and admin triage
(Phase 11 spec §49-53, Phase 14 spec §42-55). Any authenticated user
(buyer/farmer/driver) can open a ticket; the admin surface is role-gated
via `support.read`/`support.manage`. Messaging goes through the ticket's
own `type=SUPPORT` conversation (see `SupportService`)."""

import uuid

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user, require_permission
from app.core.redis import get_redis
from app.models.enums import SupportTicketPriority, SupportTicketStatus
from app.models.user import User
from app.repositories.admin_rbac_repository import AdminUserRepository
from app.schemas.pagination import Page
from app.schemas.support import (
    SupportMessageCreate,
    SupportTicketAssignUpdate,
    SupportTicketCreate,
    SupportTicketDetailRead,
    SupportTicketNoteCreate,
    SupportTicketNoteRead,
    SupportTicketPriorityUpdate,
    SupportTicketRead,
    SupportTicketStatusUpdate,
)
from app.services.support_service import SupportService

router = APIRouter(prefix="/support", tags=["support"])
admin_router = APIRouter(prefix="/admin/support", tags=["admin"])

_require_read = require_permission("support.read")
_require_manage = require_permission("support.manage")


def get_support_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> SupportService:
    return SupportService(db, redis_client)


def _to_detail(ticket, messages, message_service) -> SupportTicketDetailRead:
    conversation = None
    if ticket.conversation_id is not None:
        conversation = message_service.conversations_repo.get(ticket.conversation_id)
    return SupportTicketDetailRead(
        id=ticket.id,
        user_id=ticket.user_id,
        ticket_number=ticket.ticket_number,
        category=ticket.category,
        subject=ticket.subject,
        description=ticket.description,
        priority=ticket.priority,
        status=ticket.status,
        assigned_admin_id=ticket.assigned_admin_id,
        conversation_id=ticket.conversation_id,
        sla_due_at=ticket.sla_due_at,
        escalated_at=ticket.escalated_at,
        created_at=ticket.created_at,
        updated_at=ticket.updated_at,
        messages=(
            [message_service.to_read(m, conversation, ticket.user_id) for m in messages]
            if conversation is not None
            else []
        ),
    )


@router.post("/tickets", response_model=SupportTicketRead, status_code=201, summary="Open a ticket")
def create_ticket(
    payload: SupportTicketCreate,
    user: User = Depends(get_current_active_user),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketRead:
    return SupportTicketRead.model_validate(service.create(user, payload))


@router.get("/tickets", response_model=Page[SupportTicketRead], summary="My tickets")
def list_my_tickets(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_active_user),
    service: SupportService = Depends(get_support_service),
) -> Page[SupportTicketRead]:
    items, total = service.list_for_user(user.id, page=page, page_size=page_size)
    return Page.of(
        [SupportTicketRead.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/tickets/{ticket_id}",
    response_model=SupportTicketDetailRead,
    summary="Ticket detail + messages",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def get_ticket(
    ticket_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketDetailRead:
    ticket = service.get_owned(ticket_id, user.id)
    messages = service.get_messages(ticket, user)
    return _to_detail(ticket, messages, service.message_service)


@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=SupportTicketDetailRead,
    summary="Reply to my own ticket",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def add_message(
    ticket_id: uuid.UUID,
    payload: SupportMessageCreate,
    user: User = Depends(get_current_active_user),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketDetailRead:
    ticket = service.get_owned(ticket_id, user.id)
    service.add_user_message(ticket, user, payload.message)
    ticket = service.get_owned(ticket_id, user.id)
    messages = service.get_messages(ticket, user)
    return _to_detail(ticket, messages, service.message_service)


@admin_router.get("", response_model=Page[SupportTicketRead], summary="List tickets")
def admin_list_tickets(
    status: SupportTicketStatus | None = None,
    priority: SupportTicketPriority | None = None,
    assigned_admin_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: SupportService = Depends(get_support_service),
) -> Page[SupportTicketRead]:
    items, total = service.admin_list(
        status=status,
        priority=priority,
        assigned_admin_id=assigned_admin_id,
        page=page,
        page_size=page_size,
    )
    return Page.of(
        [SupportTicketRead.model_validate(t) for t in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@admin_router.get(
    "/{ticket_id}",
    response_model=SupportTicketDetailRead,
    summary="Ticket detail (admin)",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_get_ticket(
    ticket_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketDetailRead:
    ticket = service.admin_get(ticket_id)
    messages = service.admin_get_messages(ticket)
    return _to_detail(ticket, messages, service.message_service)


@admin_router.post(
    "/{ticket_id}/reply",
    response_model=SupportTicketDetailRead,
    summary="Reply to a ticket",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_reply(
    ticket_id: uuid.UUID,
    payload: SupportMessageCreate,
    admin: User = Depends(_require_manage),
    service: SupportService = Depends(get_support_service),
    db: Session = Depends(get_db),
) -> SupportTicketDetailRead:
    admin_user = AdminUserRepository(db).get_by_user_id(admin.id)
    admin_user_id = admin_user.id if admin_user else admin.id
    service.admin_reply(ticket_id, admin_user_id, payload.message)
    ticket = service.admin_get(ticket_id)
    messages = service.admin_get_messages(ticket)
    return _to_detail(ticket, messages, service.message_service)


@admin_router.patch(
    "/{ticket_id}/status",
    response_model=SupportTicketRead,
    summary="Change ticket status",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_set_status(
    ticket_id: uuid.UUID,
    payload: SupportTicketStatusUpdate,
    _admin: User = Depends(_require_manage),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketRead:
    return SupportTicketRead.model_validate(service.admin_set_status(ticket_id, payload.status))


@admin_router.patch(
    "/{ticket_id}/priority",
    response_model=SupportTicketRead,
    summary="Change ticket priority",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_set_priority(
    ticket_id: uuid.UUID,
    payload: SupportTicketPriorityUpdate,
    _admin: User = Depends(_require_manage),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketRead:
    return SupportTicketRead.model_validate(service.admin_set_priority(ticket_id, payload.priority))


@admin_router.patch(
    "/{ticket_id}/assign",
    response_model=SupportTicketRead,
    summary="Assign a ticket to an admin (or unassign, with null)",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_assign(
    ticket_id: uuid.UUID,
    payload: SupportTicketAssignUpdate,
    _admin: User = Depends(_require_manage),
    service: SupportService = Depends(get_support_service),
) -> SupportTicketRead:
    return SupportTicketRead.model_validate(service.admin_assign(ticket_id, payload.admin_user_id))


@admin_router.get(
    "/{ticket_id}/notes",
    response_model=list[SupportTicketNoteRead],
    summary="Internal notes (admin-only, never user-visible)",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_list_notes(
    ticket_id: uuid.UUID,
    _admin: User = Depends(_require_read),
    service: SupportService = Depends(get_support_service),
) -> list[SupportTicketNoteRead]:
    return [SupportTicketNoteRead.model_validate(n) for n in service.admin_list_notes(ticket_id)]


@admin_router.post(
    "/{ticket_id}/notes",
    response_model=SupportTicketNoteRead,
    status_code=201,
    summary="Add an internal note",
    responses={404: {"description": "SUPPORT_TICKET_NOT_FOUND"}},
)
def admin_add_note(
    ticket_id: uuid.UUID,
    payload: SupportTicketNoteCreate,
    admin: User = Depends(_require_manage),
    service: SupportService = Depends(get_support_service),
    db: Session = Depends(get_db),
) -> SupportTicketNoteRead:
    admin_user = AdminUserRepository(db).get_by_user_id(admin.id)
    admin_user_id = admin_user.id if admin_user else None
    note = service.admin_add_note(ticket_id, admin_user_id, payload.note)
    return SupportTicketNoteRead.model_validate(note)
