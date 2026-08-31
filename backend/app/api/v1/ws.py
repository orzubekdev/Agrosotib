"""WebSocket endpoints (Phase 9 spec §10-12, §43-44).

`GET /api/v1/ws` is the generic, any-role endpoint: JWT auth via `?token=`
(the browser WebSocket API can't set an Authorization header on the
handshake), auto-subscribed to the caller's own `user:{id}` channel, and a
simple JSON subscribe/unsubscribe protocol for `order:{id}`/`delivery:{id}`/
`driver:{id}` channels — each checked against `WebSocketService.
can_subscribe()` so a buyer can't watch another buyer's order (spec §12).

`GET /api/v1/ws/driver` is Phase 8's original driver-only endpoint, kept
as-is for the existing driver frontend — it's equivalent to connecting to
the generic endpoint and subscribing to `driver:{own_id}`.
"""

import json
import uuid

import redis
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.core.security import TokenType, decode_token
from app.core.ws_manager import broadcast_threadsafe, connection_manager, driver_connections
from app.models.enums import UserRole
from app.repositories.conversation_repository import ConversationParticipantRepository
from app.repositories.driver_repository import DriverProfileRepository
from app.repositories.user_repository import UserRepository
from app.services.presence_service import PresenceService
from app.services.rate_limit_service import RateLimitService
from app.services.websocket_service import WebSocketService

router = APIRouter(prefix="/ws", tags=["websocket"])


def _authenticate(db: Session, token: str):
    try:
        payload = decode_token(token, expected_type=TokenType.ACCESS)
        user_id = uuid.UUID(payload["sub"])
    except Exception:
        return None
    return UserRepository(db).get(user_id)


def _connection_allowed(redis_client: redis.Redis, user_id: uuid.UUID) -> bool:
    """Connection-attempt rate limit (spec §53) — guards against a client
    reconnect-looping past this project's own backoff (or a hostile one
    ignoring it) from opening unbounded connections for one user."""
    settings = get_settings()
    return RateLimitService(redis_client).hit(
        f"ws_connect_rl:{user_id}",
        limit=settings.websocket_connect_rate_limit_per_minute,
        window_seconds=60,
    )


@router.websocket("")
async def websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(...),
    channels: str = Query(""),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> None:
    user = _authenticate(db, token)
    if user is None:
        await websocket.close(code=4401)
        return
    if not _connection_allowed(redis_client, user.id):
        await websocket.close(code=4429)
        return

    await connection_manager.connect(websocket)
    connection_manager.subscribe(websocket, f"user:{user.id}")

    ws_service = WebSocketService(db)
    presence = PresenceService(redis_client)
    presence.mark_online(user.id)
    _broadcast_presence(db, user.id, online=True)

    for requested in (c.strip() for c in channels.split(",")):
        if requested:
            _try_subscribe(websocket, ws_service, user, requested)

    try:
        while True:
            raw = await websocket.receive_text()
            # Any frame at all counts as activity — refresh the presence
            # TTL so an actively-chatting-but-otherwise-quiet client
            # doesn't flicker offline mid-conversation (spec §89).
            presence.mark_online(user.id)
            try:
                message = json.loads(raw)
            except (TypeError, ValueError):
                continue
            action = message.get("action")
            channel = message.get("channel")
            if not isinstance(channel, str):
                continue
            if action == "subscribe":
                _try_subscribe(websocket, ws_service, user, channel)
            elif action == "unsubscribe":
                connection_manager.unsubscribe(websocket, channel)
                await websocket.send_json({"event": "UNSUBSCRIBED", "channel": channel})
            elif action in ("typing.start", "typing.stop"):
                # Never persisted (spec §12) — a pure re-broadcast to
                # whoever else is subscribed to this channel, and only if
                # the sender is actually authorized to be on it.
                if ws_service.can_subscribe(user, channel):
                    await connection_manager.broadcast(
                        channel, {"event": action, "channel": channel, "user_id": str(user.id)}
                    )
    except WebSocketDisconnect:
        connection_manager.disconnect(websocket)
        presence.mark_offline(user.id)
        _broadcast_presence(db, user.id, online=False)


def _broadcast_presence(db: Session, user_id: uuid.UUID, *, online: bool) -> None:
    """Privacy-scoped (spec §13) — only to conversations this user is
    actually a participant of, never a global roster."""
    conversation_ids = ConversationParticipantRepository(db).list_conversation_ids_for_user(user_id)
    for conversation_id in conversation_ids:
        broadcast_threadsafe(
            f"conversation:{conversation_id}",
            {"event": "presence.changed", "user_id": str(user_id), "online": online},
        )


def _try_subscribe(websocket: WebSocket, ws_service: WebSocketService, user, channel: str) -> None:
    if ws_service.can_subscribe(user, channel):
        connection_manager.subscribe(websocket, channel)
    # Denial is silent-but-logged-by-omission (no exception raised): a
    # WebSocket has no per-message HTTP status code, and refusing the whole
    # connection over one bad subscribe request would be disproportionate —
    # the client's own request for that specific channel just never
    # confirms/joins.


@router.websocket("/driver")
async def driver_websocket(
    websocket: WebSocket,
    token: str = Query(...),
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
) -> None:
    user = _authenticate(db, token)
    if user is None or user.role != UserRole.DRIVER:
        await websocket.close(code=4403 if user is not None else 4401)
        return
    if not _connection_allowed(redis_client, user.id):
        await websocket.close(code=4429)
        return

    driver = DriverProfileRepository(db).get_by_user_id(user.id)
    if driver is None:
        await websocket.close(code=4404)
        return

    await driver_connections.connect(driver.id, websocket)
    try:
        while True:
            # No client->server protocol here — this just keeps the socket
            # open and detects disconnects. A driver's own actions (accept/
            # reject/status updates) go through the regular REST endpoints.
            await websocket.receive_text()
    except WebSocketDisconnect:
        driver_connections.disconnect(driver.id, websocket)
