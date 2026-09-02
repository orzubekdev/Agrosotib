"""In-app notification CRUD + read state (Phase 9 spec §23-26, §29). `create`
(Phase 7) inserts a row; everything else here — list/mark-read/unread-count —
is new this phase, closing the gap the old docstring flagged ("reading is a
later phase")."""

# Deferred annotation evaluation (PEP 563) — `list_for_user`'s return type
# below is `Page[Notification]`: Page is a Pydantic generic and Notification
# is a raw SQLAlchemy ORM class, and under this project's pinned Pydantic
# version, evaluating that subscript *at all* (which a bare annotation
# normally does, eagerly, the moment this module is imported) triggers full
# pydantic-core schema generation for Notification and crashes with
# PydanticSchemaGenerationError — even though this annotation is never
# used as a response_model/validated value (the actual ORM->schema
# conversion happens in the router via NotificationRead.model_validate()).
# This import keeps every annotation in this file an unevaluated string
# instead, which is all a return-type-only annotation ever needed to be.
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import CriticalNotificationTypeError, NotificationNotFoundError
from app.models.enums import NotificationChannel, NotificationPriority, NotificationType, UserRole
from app.models.notification import Notification
from app.models.notification_type_preference import NotificationTypePreference
from app.repositories.notification_repository import (
    NotificationPreferenceRepository,
    NotificationRepository,
)
from app.repositories.notification_type_preference_repository import (
    NotificationTypePreferenceRepository,
)
from app.repositories.user_repository import UserRepository
from app.schemas.notification_type_preference import NotificationTypePreferenceUpdate
from app.schemas.pagination import Page

# A user can never fully silence these (spec §31) — enforced both at the
# preference-write layer (`set_type_preference` rejects a disable attempt)
# and at the read layer (`is_channel_enabled` always returns True for
# these regardless of what's stored, so a pre-existing row somehow set to
# False — e.g. written before this rule existed — still can't suppress
# delivery).
CRITICAL_NOTIFICATION_TYPES = frozenset(
    {
        NotificationType.PAYMENT_SUCCESS,
        NotificationType.PAYMENT_FAILED,
        NotificationType.REFUND_COMPLETED,
        NotificationType.SECURITY_ALERT,
    }
)

# Priority classification (spec §34) — not persisted, just a lookup used to
# order/flag provider fan-out (e.g. a future real push provider could mark
# HIGH/URGENT as high-priority APNs/FCM messages). Unlisted types default to
# NORMAL.
PRIORITY_BY_TYPE: dict[NotificationType, NotificationPriority] = {
    NotificationType.DRIVER_ASSIGNED: NotificationPriority.HIGH,
    NotificationType.DRIVER_ARRIVED: NotificationPriority.HIGH,
    NotificationType.PAYMENT_FAILED: NotificationPriority.HIGH,
    NotificationType.PAYMENT_SUCCESS: NotificationPriority.NORMAL,
    NotificationType.DELIVERY_DELAY_WARNING: NotificationPriority.URGENT,
    NotificationType.ORDER_CANCELLED: NotificationPriority.HIGH,
    NotificationType.NEW_DRIVER_JOB: NotificationPriority.HIGH,
}


def priority_of(type: NotificationType) -> NotificationPriority:
    return PRIORITY_BY_TYPE.get(type, NotificationPriority.NORMAL)


class NotificationService:
    def __init__(self, db: Session):
        self.db = db
        self.notifications = NotificationRepository(db)
        self.preferences = NotificationPreferenceRepository(db)
        self.type_preferences = NotificationTypePreferenceRepository(db)
        self.users = UserRepository(db)

    def create(
        self,
        user_id: uuid.UUID,
        type: NotificationType,
        title: str,
        body: str,
        *,
        data: dict | None = None,
    ) -> Notification:
        notification = Notification(user_id=user_id, type=type, title=title, body=body, data=data)
        self.db.add(notification)
        self.db.flush()
        return notification

    def send_to_user(
        self,
        user_id: uuid.UUID,
        type: NotificationType,
        title: str,
        body: str,
        *,
        data: dict | None = None,
    ) -> Notification | None:
        """Same as `create()`, but honours the user's in-app opt-out (spec
        §27) — most callers that create a notification as a direct
        consequence of the user's own action (e.g. their own order status
        changing) should keep using `create()` unconditionally; this is for
        callers that want the preference respected (the outbox worker)."""
        prefs = self.preferences.get_or_create(user_id)
        if not prefs.in_app:
            return None
        return self.create(user_id, type, title, body, data=data)

    def send_to_role(
        self,
        role: UserRole,
        type: NotificationType,
        title: str,
        body: str,
        *,
        data: dict | None = None,
    ) -> list[Notification]:
        """Broadcast to every active user of a role (e.g. every admin) —
        spec §29's `send_to_role`."""
        users = self.users.list_active_by_role(role)
        return [self.create(u.id, type, title, body, data=data) for u in users]

    def is_channel_enabled(
        self, user_id: uuid.UUID, type: NotificationType, channel: NotificationChannel
    ) -> bool:
        """Resolves one (user, type, channel) triple (spec §29-31) — a
        per-type override wins if set; otherwise falls back to the global
        channel toggle (Phase 9). Critical types (`CRITICAL_NOTIFICATION_
        TYPES`) always resolve True, full stop."""
        if type in CRITICAL_NOTIFICATION_TYPES:
            return True

        override = self.type_preferences.get_for_type(user_id, type)
        column = {
            NotificationChannel.IN_APP: "in_app_enabled",
            NotificationChannel.PUSH: "push_enabled",
            NotificationChannel.EMAIL: "email_enabled",
            NotificationChannel.SMS: "sms_enabled",
        }.get(channel)
        if override is not None and column is not None:
            value = getattr(override, column)
            if value is not None:
                return value

        prefs = self.preferences.get_or_create(user_id)
        return {
            NotificationChannel.IN_APP: prefs.in_app,
            NotificationChannel.PUSH: prefs.push,
            NotificationChannel.EMAIL: prefs.email,
            NotificationChannel.SMS: prefs.sms,
            NotificationChannel.TELEGRAM: prefs.telegram,
        }.get(channel, False)

    def list_type_preferences(self, user_id: uuid.UUID) -> list[NotificationTypePreference]:
        return self.type_preferences.list_for_user(user_id)

    def set_type_preference(
        self, user_id: uuid.UUID, type: NotificationType, payload: NotificationTypePreferenceUpdate
    ) -> NotificationTypePreference:
        if type in CRITICAL_NOTIFICATION_TYPES:
            for field, value in payload.model_dump(exclude_unset=True).items():
                if value is False:
                    raise CriticalNotificationTypeError(
                        f"{type.value} cannot be disabled for {field.removesuffix('_enabled')}"
                    )

        override = self.type_preferences.get_for_type(user_id, type)
        if override is None:
            override = NotificationTypePreference(user_id=user_id, notification_type=type)
            self.db.add(override)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(override, field, value)
        self.db.commit()
        self.db.refresh(override)
        return override

    def list_for_user(
        self,
        user_id: uuid.UUID,
        *,
        is_read: bool | None,
        type: NotificationType | None,
        page: int,
        page_size: int,
    ) -> Page[Notification]:
        items, total = self.notifications.list_for_user_paginated(
            user_id, is_read=is_read, type=type, page=page, page_size=page_size
        )
        return Page.of(items, page=page, page_size=page_size, total=total)

    def get_unread_count(self, user_id: uuid.UUID) -> int:
        return self.notifications.unread_count(user_id)

    def _get_owned(self, user_id: uuid.UUID, notification_id: uuid.UUID) -> Notification:
        notification = self.notifications.get_owned(notification_id, user_id)
        if notification is None:
            raise NotificationNotFoundError("Notification not found")
        return notification

    def mark_read(self, user_id: uuid.UUID, notification_id: uuid.UUID) -> Notification:
        notification = self._get_owned(user_id, notification_id)
        if not notification.is_read:
            notification.is_read = True
            notification.read_at = datetime.now(UTC)
            self.db.commit()
        return notification

    def mark_all_read(self, user_id: uuid.UUID) -> int:
        count = self.notifications.mark_all_read(user_id)
        self.db.commit()
        return count

    def delete(self, user_id: uuid.UUID, notification_id: uuid.UUID) -> None:
        notification = self._get_owned(user_id, notification_id)
        self.notifications.delete(notification)
        self.db.commit()
