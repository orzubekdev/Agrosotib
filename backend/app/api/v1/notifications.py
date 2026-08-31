"""Notification center (Phase 9 spec §23-26)."""

import uuid

import redis
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.core.exceptions import NotificationRateLimitError
from app.core.redis import get_redis
from app.models.enums import NotificationType
from app.models.user import User
from app.schemas.base import MessageResponse
from app.schemas.notification import NotificationRead, UnreadCountRead
from app.schemas.pagination import Page
from app.services.notification_service import NotificationService
from app.services.rate_limit_service import RateLimitService

router = APIRouter(prefix="/notifications", tags=["notifications"])


def get_notification_service(db: Session = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


@router.get("", response_model=Page[NotificationRead], summary="List my notifications")
def list_notifications(
    is_read: bool | None = None,
    type: NotificationType | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
) -> Page[NotificationRead]:
    result = service.list_for_user(
        user.id, is_read=is_read, type=type, page=page, page_size=page_size
    )
    return Page.of(
        [NotificationRead.model_validate(n) for n in result.items],
        page=result.page,
        page_size=result.page_size,
        total=result.total,
    )


@router.get("/unread-count", response_model=UnreadCountRead, summary="Unread notification count")
def unread_count(
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
) -> UnreadCountRead:
    return UnreadCountRead(count=service.get_unread_count(user.id))


@router.post(
    "/read-all",
    response_model=MessageResponse,
    summary="Mark every notification read",
    responses={429: {"description": "NOTIFICATION_RATE_LIMIT"}},
)
def mark_all_read(
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
    redis_client: redis.Redis = Depends(get_redis),
) -> MessageResponse:
    settings = get_settings()
    if not RateLimitService(redis_client).hit(
        f"notification_mark_all_rl:{user.id}",
        limit=settings.notification_mark_all_rate_limit_per_minute,
        window_seconds=60,
    ):
        raise NotificationRateLimitError("Too many mark-all-read requests — try again shortly")
    count = service.mark_all_read(user.id)
    return MessageResponse(message=f"{count} notifications marked read")


@router.post(
    "/{notification_id}/read",
    response_model=NotificationRead,
    summary="Mark one notification read",
    responses={404: {"description": "NOTIFICATION_NOT_FOUND"}},
)
def mark_read(
    notification_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationRead:
    return NotificationRead.model_validate(service.mark_read(user.id, notification_id))


@router.delete(
    "/{notification_id}",
    response_model=MessageResponse,
    summary="Delete one notification",
    responses={404: {"description": "NOTIFICATION_NOT_FOUND"}},
)
def delete_notification(
    notification_id: uuid.UUID,
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
) -> MessageResponse:
    service.delete(user.id, notification_id)
    return MessageResponse(message="Notification deleted")
