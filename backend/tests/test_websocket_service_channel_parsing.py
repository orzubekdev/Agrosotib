"""Pure logic — no DB needed. Malformed-channel rejection happens before any
query runs, so these exercise that fast path directly (a `None` db is safe
here specifically because none of these branches ever touch `self.db`)."""

import uuid
from dataclasses import dataclass

from app.services.websocket_service import WebSocketService


@dataclass
class _FakeUser:
    id: uuid.UUID


def test_rejects_channel_without_colon():
    service = WebSocketService(None)
    assert service.can_subscribe(_FakeUser(uuid.uuid4()), "garbage") is False


def test_rejects_unknown_channel_kind():
    service = WebSocketService(None)
    user_id = uuid.uuid4()
    assert service.can_subscribe(_FakeUser(user_id), f"something:{user_id}") is False


def test_rejects_non_uuid_channel_id():
    service = WebSocketService(None)
    assert service.can_subscribe(_FakeUser(uuid.uuid4()), "order:not-a-uuid") is False


def test_user_channel_allows_only_own_id():
    service = WebSocketService(None)
    own_id = uuid.uuid4()
    other_id = uuid.uuid4()
    user = _FakeUser(own_id)
    assert service.can_subscribe(user, f"user:{own_id}") is True
    assert service.can_subscribe(user, f"user:{other_id}") is False
