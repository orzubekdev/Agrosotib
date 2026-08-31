"""Device token registry — registration, multi-device, revoke (Phase 9 spec
§31-33, tests #19-20). DB required."""

import pytest

from app.core.exceptions import DeviceNotFoundError
from app.models.enums import DevicePlatform
from app.services.push_service import PushService
from tests.factories import make_buyer


def test_register_creates_new_device(db):
    buyer = make_buyer(db)
    device = PushService(db).register(
        buyer.user_id, device_token="tok-1", platform=DevicePlatform.WEB
    )
    assert device.is_active is True
    assert device.platform == DevicePlatform.WEB


def test_register_same_token_twice_reactivates_instead_of_duplicating(db):
    buyer = make_buyer(db)
    service = PushService(db)
    first = service.register(buyer.user_id, device_token="tok-1", platform=DevicePlatform.WEB)
    first.is_active = False
    db.commit()

    second = service.register(buyer.user_id, device_token="tok-1", platform=DevicePlatform.WEB)

    assert second.id == first.id
    assert second.is_active is True
    assert len(service.list_for_user(buyer.user_id)) == 1


def test_user_can_register_multiple_distinct_devices(db):
    buyer = make_buyer(db)
    service = PushService(db)
    service.register(buyer.user_id, device_token="phone", platform=DevicePlatform.ANDROID)
    service.register(buyer.user_id, device_token="laptop", platform=DevicePlatform.WEB)

    devices = service.list_for_user(buyer.user_id)
    assert len(devices) == 2


def test_revoke_deactivates_without_deleting(db):
    buyer = make_buyer(db)
    service = PushService(db)
    device = service.register(buyer.user_id, device_token="tok-1", platform=DevicePlatform.WEB)

    service.revoke(buyer.user_id, device.id)

    assert service.list_for_user(buyer.user_id) == []


def test_revoke_someone_elses_device_raises_not_found(db):
    owner = make_buyer(db)
    intruder = make_buyer(db)
    service = PushService(db)
    device = service.register(owner.user_id, device_token="tok-1", platform=DevicePlatform.WEB)

    with pytest.raises(DeviceNotFoundError):
        service.revoke(intruder.user_id, device.id)
