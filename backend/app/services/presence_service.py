"""Online/offline presence (Phase 14 spec §13, §89-90) — Redis-only, TTL-
driven, never persisted to Postgres. A user is ONLINE for as long as their
`presence:{user_id}` key exists; the WebSocket endpoint refreshes it on
connect and on every frame received, and deletes it on a clean disconnect
— an unclean disconnect (crash, network drop) is still caught by the TTL
expiring on its own within `PRESENCE_TTL_SECONDS`.

Privacy (spec §13): presence is never broadcast globally — only to the
`conversation:{id}` channels the user is an active participant of, via
`ConversationParticipantRepository.list_conversation_ids_for_user()`.
"""

import uuid

import redis

from app.core.config import get_settings

_PRESENCE_KEY_PREFIX = "presence:"


class PresenceService:
    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.settings = get_settings()

    def mark_online(self, user_id: uuid.UUID) -> None:
        self.redis.set(
            f"{_PRESENCE_KEY_PREFIX}{user_id}", "1", ex=self.settings.presence_ttl_seconds
        )

    def mark_offline(self, user_id: uuid.UUID) -> None:
        self.redis.delete(f"{_PRESENCE_KEY_PREFIX}{user_id}")

    def is_online(self, user_id: uuid.UUID) -> bool:
        return bool(self.redis.exists(f"{_PRESENCE_KEY_PREFIX}{user_id}"))
