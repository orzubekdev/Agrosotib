"""Device token registry (Phase 9 spec §31-33) — what `PushNotificationProvider`
(app/services/notification_providers.py) reads to know where to send a push.
Registration is idempotent per (user, token): re-registering the same device
just bumps `last_seen_at` and re-activates it if it had been revoked.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import DeviceNotFoundError
from app.models.enums import DevicePlatform
from app.models.user_device import UserDevice
from app.repositories.notification_repository import UserDeviceRepository


class PushService:
    def __init__(self, db: Session):
        self.db = db
        self.devices = UserDeviceRepository(db)

    def register(
        self, user_id: uuid.UUID, *, device_token: str, platform: DevicePlatform
    ) -> UserDevice:
        existing = self.devices.get_by_user_and_token(user_id, device_token)
        if existing is not None:
            existing.platform = platform
            existing.is_active = True
            existing.last_seen_at = datetime.now(UTC)
            self.db.commit()
            return existing

        device = UserDevice(
            user_id=user_id, device_token=device_token, platform=platform, is_active=True
        )
        self.db.add(device)
        self.db.commit()
        self.db.refresh(device)
        return device

    def list_for_user(self, user_id: uuid.UUID) -> list[UserDevice]:
        return self.devices.list_active_for_user(user_id)

    def revoke(self, user_id: uuid.UUID, device_id: uuid.UUID) -> None:
        """A device token is revoked (not deleted) on logout (spec §32) — the
        row stays as history but stops receiving push."""
        device = self.devices.get_owned(device_id, user_id)
        if device is None:
            raise DeviceNotFoundError("Device not found")
        device.is_active = False
        self.db.commit()

    def revoke_by_token(self, user_id: uuid.UUID, device_token: str) -> None:
        device = self.devices.get_by_user_and_token(user_id, device_token)
        if device is not None:
            device.is_active = False
            self.db.commit()
