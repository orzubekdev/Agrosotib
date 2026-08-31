"""Provider abstraction for non-in-app notification channels (Phase 9 spec
§30-31). `InAppNotificationProvider` is the only one that's "real" in the
sense of writing durable state a user actually sees in this app; Push/SMS/
Email/Telegram are honest MVP stand-ins — logging what *would* be sent,
succeeding unless told to fail (same `should_fail` injection pattern
Phase 7's `MockPaymentProvider` already uses for testing the retry/failure
path) — real integrations (FCM, an SMS gateway, an email provider, a
Telegram bot) are future work explicitly out of scope for this phase (spec
§66 DON'T DO).

`workers/outbox_worker.py` is the only caller — it fans an outbox event out
to every channel the target user has enabled in their
`NotificationPreference`.
"""

import logging
from collections.abc import Callable
from typing import Protocol

from sqlalchemy.orm import Session

from app.models.enums import NotificationChannel
from app.models.notification import Notification
from app.models.notification_preference import NotificationPreference
from app.models.user import User
from app.services.notification_service import NotificationService
from app.services.push_service import PushService

logger = logging.getLogger("agrosotib.notifications")


class NotificationProvider(Protocol):
    def send(self, *, user: User, title: str, body: str, data: dict) -> bool: ...


class InAppNotificationProvider:
    """Writes a `Notification` row directly — used by the outbox worker only
    for events with no existing synchronous in-app creator (currently just
    `DELIVERY_DELAY_WARNING`, spec §50). Order/driver events already get
    their in-app row synchronously at the point they're raised (Phase 7/8
    behaviour, unchanged) — routing them through this provider too would
    double-write."""

    def __init__(self, db: Session, notification_type):
        self.db = db
        self.notification_type = notification_type

    def send(self, *, user: User, title: str, body: str, data: dict) -> bool:
        self.db.add(
            Notification(
                user_id=user.id, type=self.notification_type, title=title, body=body, data=data
            )
        )
        self.db.flush()
        return True


class _MockChannelProvider:
    """Shared shape for the mock Push/SMS/Email/Telegram providers — logs
    what would have been sent and reports success, with an injectable
    failure hook so outbox retry/dead-letter (spec §7-9) has something real
    to exercise in tests."""

    channel_name = "MOCK"

    def __init__(self, should_fail: Callable[[User], bool] | None = None):
        self._should_fail = should_fail

    def send(self, *, user: User, title: str, body: str, data: dict) -> bool:
        if self._should_fail is not None and self._should_fail(user):
            return False
        logger.info("[%s] -> user=%s title=%r", self.channel_name, user.id, title)
        return True


class PushNotificationProvider(_MockChannelProvider):
    channel_name = "PUSH"

    def __init__(self, db: Session, should_fail: Callable[[User], bool] | None = None):
        super().__init__(should_fail)
        self.push = PushService(db)

    def send(self, *, user: User, title: str, body: str, data: dict) -> bool:
        devices = self.push.list_for_user(user.id)
        if not devices:
            return False
        return super().send(user=user, title=title, body=body, data=data)


class SmsNotificationProvider(_MockChannelProvider):
    channel_name = "SMS"


class EmailNotificationProvider(_MockChannelProvider):
    channel_name = "EMAIL"


class TelegramNotificationProvider(_MockChannelProvider):
    channel_name = "TELEGRAM"


def enabled_providers(
    db: Session, preferences: NotificationPreference, notification_type=None
) -> list[NotificationProvider]:
    """The non-in-app providers a user has actually opted into — in-app is
    handled separately (see the module docstring).

    `notification_type` is optional (Phase 14 spec §29-30) — when the
    caller can supply one (a real `NotificationType` enum member, not
    every free-form outbox `event_type` string maps to one), per-type
    overrides are consulted via `NotificationService.is_channel_enabled`;
    telegram has no per-type column (spec's own `notification_preferences`
    shape omits it) so it always falls back to the global toggle. Omitting
    it keeps the original global-toggle-only behavior unchanged."""

    def _enabled(channel: NotificationChannel, global_value: bool) -> bool:
        if notification_type is None:
            return global_value
        return NotificationService(db).is_channel_enabled(
            preferences.user_id, notification_type, channel
        )

    providers: list[NotificationProvider] = []
    if _enabled(NotificationChannel.PUSH, preferences.push):
        providers.append(PushNotificationProvider(db))
    if _enabled(NotificationChannel.SMS, preferences.sms):
        providers.append(SmsNotificationProvider())
    if _enabled(NotificationChannel.EMAIL, preferences.email):
        providers.append(EmailNotificationProvider())
    if preferences.telegram:
        providers.append(TelegramNotificationProvider())
    return providers
