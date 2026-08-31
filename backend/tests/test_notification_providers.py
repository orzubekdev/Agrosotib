"""Pure logic — no DB needed. Mock provider send/fail behaviour (Phase 9
spec §30-31) and notification priority classification (spec §34)."""

from dataclasses import dataclass

from app.models.enums import NotificationPriority, NotificationType
from app.services.notification_providers import (
    EmailNotificationProvider,
    SmsNotificationProvider,
    TelegramNotificationProvider,
)
from app.services.notification_service import priority_of


@dataclass
class _FakeUser:
    id: str = "u1"


def test_mock_provider_succeeds_by_default():
    provider = SmsNotificationProvider()
    assert provider.send(user=_FakeUser(), title="T", body="B", data={}) is True


def test_mock_provider_respects_should_fail_hook():
    provider = EmailNotificationProvider(should_fail=lambda user: True)
    assert provider.send(user=_FakeUser(), title="T", body="B", data={}) is False


def test_mock_provider_should_fail_is_per_user():
    provider = TelegramNotificationProvider(should_fail=lambda user: user.id == "blocked")
    assert provider.send(user=_FakeUser(id="blocked"), title="T", body="B", data={}) is False
    assert provider.send(user=_FakeUser(id="ok"), title="T", body="B", data={}) is True


def test_priority_of_known_type_is_high():
    assert priority_of(NotificationType.DRIVER_ASSIGNED) == NotificationPriority.HIGH


def test_priority_of_unlisted_type_defaults_to_normal():
    assert priority_of(NotificationType.NEW_ORDER) == NotificationPriority.NORMAL


def test_priority_of_sla_warning_is_urgent():
    assert priority_of(NotificationType.DELIVERY_DELAY_WARNING) == NotificationPriority.URGENT
