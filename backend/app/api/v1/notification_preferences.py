"""Per-channel notification opt-in/out (Phase 9 spec §27-28) + per-type
overrides layered on top (Phase 14 spec §29-31)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_active_user
from app.models.enums import NotificationType
from app.models.user import User
from app.repositories.notification_repository import NotificationPreferenceRepository
from app.schemas.notification_preference import (
    NotificationPreferenceRead,
    NotificationPreferenceUpdate,
)
from app.schemas.notification_type_preference import (
    NotificationTypePreferenceRead,
    NotificationTypePreferenceUpdate,
)
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notification-preferences", tags=["notifications"])


def get_repository(db: Session = Depends(get_db)) -> NotificationPreferenceRepository:
    return NotificationPreferenceRepository(db)


def get_notification_service(db: Session = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


@router.get("", response_model=NotificationPreferenceRead, summary="My notification preferences")
def get_preferences(
    user: User = Depends(get_current_active_user),
    repo: NotificationPreferenceRepository = Depends(get_repository),
) -> NotificationPreferenceRead:
    return NotificationPreferenceRead.model_validate(repo.get_or_create(user.id))


@router.put("", response_model=NotificationPreferenceRead, summary="Update my preferences")
def update_preferences(
    payload: NotificationPreferenceUpdate,
    user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    repo: NotificationPreferenceRepository = Depends(get_repository),
) -> NotificationPreferenceRead:
    prefs = repo.get_or_create(user.id)
    updates = payload.model_dump(exclude_unset=True)
    repo.update(prefs, **updates)
    db.commit()
    return NotificationPreferenceRead.model_validate(prefs)


@router.get(
    "/types",
    response_model=list[NotificationTypePreferenceRead],
    summary="My per-notification-type channel overrides",
)
def list_type_preferences(
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
) -> list[NotificationTypePreferenceRead]:
    return [
        NotificationTypePreferenceRead.model_validate(p)
        for p in service.list_type_preferences(user.id)
    ]


@router.put(
    "/types/{notification_type}",
    response_model=NotificationTypePreferenceRead,
    summary="Override channels for one notification type",
    responses={400: {"description": "CRITICAL_NOTIFICATION_TYPE"}},
)
def update_type_preference(
    notification_type: NotificationType,
    payload: NotificationTypePreferenceUpdate,
    user: User = Depends(get_current_active_user),
    service: NotificationService = Depends(get_notification_service),
) -> NotificationTypePreferenceRead:
    return NotificationTypePreferenceRead.model_validate(
        service.set_type_preference(user.id, notification_type, payload)
    )
