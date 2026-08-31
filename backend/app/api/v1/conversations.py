"""Unified chat API (Phase 14 spec §8-9, §11, §84-85, §95). One generic
surface for every conversation type — BUYER_FARMER/BUYER_DRIVER/
FARMER_DRIVER/SUPPORT all flow through the same endpoints; the difference
is only in how the conversation itself got created (`ConversationService`
for the first three, `SupportService` for SUPPORT)."""

import uuid
from datetime import datetime

import redis
from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.core.redis import get_redis
from app.models.enums import MessageType
from app.models.user import User
from app.schemas.base import MessageResponse
from app.schemas.conversation import (
    ConversationCreate,
    ConversationRead,
    ConversationSummary,
    CursorPage,
    MessageCreate,
    MessageRead,
    MessageReportCreate,
    MessageReportRead,
    MessageSearchResult,
    MessageUpdate,
)
from app.schemas.pagination import Page
from app.services.attachment_service import AttachmentService
from app.services.conversation_service import ConversationService
from app.services.message_service import MessageService

router = APIRouter(prefix="/conversations", tags=["conversations"])
messages_router = APIRouter(prefix="/messages", tags=["conversations"])


def get_conversation_service(db: Session = Depends(get_db)) -> ConversationService:
    return ConversationService(db)


def get_message_service(
    db: Session = Depends(get_db), redis_client: redis.Redis = Depends(get_redis)
) -> MessageService:
    return MessageService(db, redis_client)


def get_attachment_service(db: Session = Depends(get_db)) -> AttachmentService:
    return AttachmentService(db)


@router.post(
    "",
    response_model=ConversationRead,
    status_code=201,
    summary="Start (or resume) a conversation about an order",
    responses={
        403: {"description": "CHAT_NOT_ALLOWED"},
        404: {"description": "ORDER_NOT_FOUND"},
    },
)
def create_conversation(
    payload: ConversationCreate,
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationRead:
    return ConversationRead.model_validate(service.get_or_create(user, payload))


@router.get("", response_model=Page[ConversationSummary], summary="My conversations")
def list_conversations(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> Page[ConversationSummary]:
    result = service.list_for_user(user, page=page, page_size=page_size)
    summaries = []
    for conversation in result.items:
        last = message_service.messages.last_for_conversation(conversation.id)
        participant = next((p for p in conversation.participants if p.user_id == user.id), None)
        unread = (
            message_service.messages.unread_count(conversation.id, participant)
            if participant is not None
            else 0
        )
        summaries.append(
            ConversationSummary(
                conversation=ConversationRead.model_validate(conversation),
                last_message=(
                    message_service.to_read(last, conversation, user.id)
                    if last is not None
                    else None
                ),
                unread_count=unread,
            )
        )
    return Page.of(summaries, page=result.page, page_size=result.page_size, total=result.total)


@router.get(
    "/{conversation_id}",
    response_model=ConversationRead,
    summary="Conversation detail",
    responses={
        403: {"description": "CHAT_NOT_ALLOWED"},
        404: {"description": "CONVERSATION_NOT_FOUND"},
    },
)
def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
) -> ConversationRead:
    return ConversationRead.model_validate(service.get_owned(conversation_id, user))


@router.get(
    "/{conversation_id}/messages",
    response_model=CursorPage,
    summary="Message history (cursor-paginated, newest first)",
    responses={
        403: {"description": "CHAT_NOT_ALLOWED"},
        404: {"description": "CONVERSATION_NOT_FOUND"},
    },
)
def list_messages(
    conversation_id: uuid.UUID,
    before: datetime | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> CursorPage:
    conversation = service.get_owned(conversation_id, user)
    items = message_service.list_messages(conversation, user, before=before, limit=limit)
    next_cursor = items[-1].created_at.isoformat() if len(items) == limit else None
    return CursorPage(
        items=[message_service.to_read(m, conversation, user.id) for m in items],
        next_cursor=next_cursor,
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageRead,
    status_code=201,
    summary="Send a message",
    responses={
        400: {"description": "CONVERSATION_CLOSED or UNSAFE_CONTENT"},
        403: {"description": "CHAT_NOT_ALLOWED or USER_BLOCKED"},
        429: {"description": "MESSAGE_RATE_LIMIT"},
    },
)
def send_message(
    conversation_id: uuid.UUID,
    payload: MessageCreate,
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> MessageRead:
    conversation = service.get_owned(conversation_id, user)
    message, _created = message_service.send(conversation, user, payload)
    return message_service.to_read(message, conversation, user.id)


@router.post(
    "/{conversation_id}/read",
    response_model=MessageResponse,
    summary="Mark this conversation read (updates my last_read_at)",
)
def mark_read(
    conversation_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
) -> MessageResponse:
    conversation = service.get_owned(conversation_id, user)
    service.mark_read(conversation, user)
    return MessageResponse(message="Marked read")


@router.post(
    "/{conversation_id}/attachments",
    response_model=MessageRead,
    status_code=201,
    summary="Send an image attachment (creates an IMAGE message)",
    description="JPG/PNG/WEBP only, max MAX_ATTACHMENT_SIZE_BYTES.",
    responses={
        400: {"description": "INVALID_ATTACHMENT_TYPE or ATTACHMENT_TOO_LARGE"},
        403: {"description": "CHAT_NOT_ALLOWED"},
    },
)
async def upload_attachment(
    conversation_id: uuid.UUID,
    file: UploadFile = File(...),
    caption: str = Query(""),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
    attachment_service: AttachmentService = Depends(get_attachment_service),
) -> MessageRead:
    conversation = service.get_owned(conversation_id, user)
    message, _created = message_service.send(
        conversation,
        user,
        MessageCreate(message_type=MessageType.IMAGE, content=caption or "\U0001f4f7"),
    )
    attachment_service.save(
        message.id, content_type=file.content_type or "", content=await file.read()
    )
    message_service.db.refresh(message)
    return message_service.to_read(message, conversation, user.id)


@router.get(
    "/{conversation_id}/messages/search",
    response_model=list[MessageSearchResult],
    summary="Search messages within this conversation",
)
def search_messages(
    conversation_id: uuid.UUID,
    q: str = Query(..., min_length=1),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> list[MessageSearchResult]:
    conversation = service.get_owned(conversation_id, user)
    results = message_service.search(conversation, user, q)
    return [MessageSearchResult.model_validate(m) for m in results]


@messages_router.patch(
    "/{message_id}",
    response_model=MessageResponse,
    summary="Edit a text message (within the edit window)",
    responses={
        403: {"description": "MESSAGE_EDIT_NOT_ALLOWED"},
        404: {"description": "MESSAGE_NOT_FOUND"},
    },
)
def edit_message(
    message_id: uuid.UUID,
    payload: MessageUpdate,
    conversation_id: uuid.UUID = Query(...),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> MessageResponse:
    conversation = service.get_owned(conversation_id, user)
    message_service.edit(conversation, message_id, user, payload)
    return MessageResponse(message="Message edited")


@messages_router.delete(
    "/{message_id}",
    response_model=MessageResponse,
    summary="Soft-delete my own message",
    responses={
        403: {"description": "MESSAGE_EDIT_NOT_ALLOWED"},
        404: {"description": "MESSAGE_NOT_FOUND"},
    },
)
def delete_message(
    message_id: uuid.UUID,
    conversation_id: uuid.UUID = Query(...),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> MessageResponse:
    conversation = service.get_owned(conversation_id, user)
    message_service.delete(conversation, message_id, user)
    return MessageResponse(message="Message deleted")


@messages_router.post(
    "/{message_id}/report",
    response_model=MessageReportRead,
    status_code=201,
    summary="Report a message",
    responses={404: {"description": "MESSAGE_NOT_FOUND"}},
)
def report_message(
    message_id: uuid.UUID,
    payload: MessageReportCreate,
    conversation_id: uuid.UUID = Query(...),
    user: User = Depends(get_current_active_user),
    service: ConversationService = Depends(get_conversation_service),
    message_service: MessageService = Depends(get_message_service),
) -> MessageReportRead:
    conversation = service.get_owned(conversation_id, user)
    report = message_service.report(conversation, message_id, user, payload)
    return MessageReportRead.model_validate(report)
