"""Admin monitoring/moderation surface for the communication system (Phase
14 spec §96) — conversation oversight, message-report triage, the
platform-wide notification feed, and announcement authoring. Reuses the
existing `support.*`/`admin.*`-style permission convention rather than
minting a new permission family for a handful of read-mostly endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_permission
from app.models.enums import ConversationType, NotificationType
from app.models.user import User
from app.repositories.admin_rbac_repository import AdminUserRepository
from app.repositories.message_report_repository import MessageReportRepository
from app.repositories.notification_repository import NotificationRepository
from app.schemas.announcement import AnnouncementCreate, AnnouncementRead
from app.schemas.conversation import ConversationRead, MessageReportRead
from app.schemas.notification import NotificationRead
from app.schemas.pagination import Page
from app.services.announcement_service import AnnouncementService
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/admin", tags=["admin"])

_require_read = require_permission("support.read")
_require_manage = require_permission("support.manage")


def get_conversation_service(db: Session = Depends(get_db)) -> ConversationService:
    return ConversationService(db)


def get_announcement_service(db: Session = Depends(get_db)) -> AnnouncementService:
    return AnnouncementService(db)


@router.get(
    "/conversations",
    response_model=Page[ConversationRead],
    summary="List every conversation (admin monitoring)",
)
def admin_list_conversations(
    type: ConversationType | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: ConversationService = Depends(get_conversation_service),
) -> Page[ConversationRead]:
    result = service.admin_list(type=type, page=page, page_size=page_size)
    return Page.of(
        [ConversationRead.model_validate(c) for c in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get(
    "/messages/reports",
    response_model=Page[MessageReportRead],
    summary="List reported messages",
)
def admin_list_message_reports(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[MessageReportRead]:
    items, total = MessageReportRepository(db).list_paginated(page=page, page_size=page_size)
    return Page.of(
        [MessageReportRead.model_validate(r) for r in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get(
    "/notifications",
    response_model=Page[NotificationRead],
    summary="Platform-wide notification feed (admin observability)",
)
def admin_list_notifications(
    type: NotificationType | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    db: Session = Depends(get_db),
) -> Page[NotificationRead]:
    items, total = NotificationRepository(db).list_admin_paginated(
        type=type, page=page, page_size=page_size
    )
    return Page.of(
        [NotificationRead.model_validate(n) for n in items],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post(
    "/announcements",
    response_model=AnnouncementRead,
    status_code=201,
    summary="Create a platform announcement (sent immediately or scheduled)",
)
def create_announcement(
    payload: AnnouncementCreate,
    admin: User = Depends(_require_manage),
    service: AnnouncementService = Depends(get_announcement_service),
    db: Session = Depends(get_db),
) -> AnnouncementRead:
    admin_user = AdminUserRepository(db).get_by_user_id(admin.id)
    admin_user_id = admin_user.id if admin_user else None
    return AnnouncementRead.model_validate(service.create(admin_user_id, payload))


@router.get(
    "/announcements",
    response_model=Page[AnnouncementRead],
    summary="List announcements",
)
def list_announcements(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    _admin: User = Depends(_require_read),
    service: AnnouncementService = Depends(get_announcement_service),
) -> Page[AnnouncementRead]:
    items, total = service.list_paginated(page=page, page_size=page_size)
    return Page.of(
        [AnnouncementRead.model_validate(a) for a in items],
        page=page,
        page_size=page_size,
        total=total,
    )
