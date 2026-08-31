"""Generic channel-based WebSocket connection registry (Phase 9 spec §10-12,
§20, §43-44) — replaces Phase 8's driver-only `DriverConnectionManager` with
logical channels any role can subscribe to: `user:{user_id}`,
`order:{order_id}`, `delivery:{delivery_id}`, `driver:{driver_id}`.

One process, one dict of channel -> [WebSocket] — same documented MVP
limitation Phase 8's manager already carried: fine for a single-instance API
server; scaling to N API processes needs each process subscribing to a Redis
pub/sub channel and forwarding to its own local connections instead of this
dict (Redis is already used elsewhere in this project for rate limiting/
location caching). That swap is isolated to this file.

Also bridges *synchronous* service code (most of this codebase — no
`async def` service methods) to the *async* WebSocket send call, via
`asyncio.run_coroutine_threadsafe` against the event loop captured at FastAPI
startup (`set_main_loop`, called from `app.main`). This is what lets
`OrderStatusService.transition()` — a plain synchronous method called from
both sync and async route handlers — schedule a broadcast without itself
becoming async or every one of its ~10 callers needing to await something.
"""

import asyncio
import uuid
from collections import defaultdict

from fastapi import WebSocket

_main_loop: asyncio.AbstractEventLoop | None = None


def set_main_loop(loop: asyncio.AbstractEventLoop) -> None:
    global _main_loop
    _main_loop = loop


class ConnectionManager:
    def __init__(self):
        self._channels: dict[str, list[WebSocket]] = defaultdict(list)

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()

    def subscribe(self, websocket: WebSocket, channel: str) -> None:
        connections = self._channels[channel]
        if websocket not in connections:
            connections.append(websocket)

    def unsubscribe(self, websocket: WebSocket, channel: str) -> None:
        connections = self._channels.get(channel)
        if not connections:
            return
        if websocket in connections:
            connections.remove(websocket)
        if not connections:
            self._channels.pop(channel, None)

    def disconnect(self, websocket: WebSocket) -> None:
        for channel in list(self._channels):
            self.unsubscribe(websocket, channel)

    def subscriber_count(self, channel: str) -> int:
        return len(self._channels.get(channel, []))

    def total_connections(self) -> int:
        """Unique connected sockets across every channel (Phase 11 spec
        §40 — system health's "WebSocket connections" figure). A socket
        subscribed to several channels is only counted once."""
        unique: set[int] = set()
        for connections in self._channels.values():
            unique.update(id(ws) for ws in connections)
        return len(unique)

    async def broadcast(self, channel: str, event: dict) -> None:
        for websocket in list(self._channels.get(channel, [])):
            try:
                await websocket.send_json(event)
            except Exception:
                self.unsubscribe(websocket, channel)


connection_manager = ConnectionManager()


def broadcast_threadsafe(channel: str, event: dict) -> None:
    """Fire-and-forget broadcast from synchronous code (service layer,
    the after_commit hook in `app/core/realtime_hooks.py`). A no-op if
    called before `app.main`'s startup hook has run (e.g. a script or a
    pytest run without the app's lifespan) — WebSocket delivery is always
    best-effort; the REST catch-up endpoints (spec §55-56) are the durable
    recovery path for a client that missed a frame."""
    if _main_loop is None or _main_loop.is_closed():
        return
    asyncio.run_coroutine_threadsafe(connection_manager.broadcast(channel, event), _main_loop)


class DriverConnectionManager:
    """Backward-compatible facade over `connection_manager` for the Phase 8
    call sites (`driver_offers.py`, `driver_matching_service.py`'s
    predecessor code) that already talk to a driver-scoped connection —
    equivalent to subscribing/broadcasting on `driver:{driver_id}`."""

    async def connect(self, driver_id: uuid.UUID, websocket: WebSocket) -> None:
        await connection_manager.connect(websocket)
        connection_manager.subscribe(websocket, f"driver:{driver_id}")

    def disconnect(self, driver_id: uuid.UUID, websocket: WebSocket) -> None:
        connection_manager.unsubscribe(websocket, f"driver:{driver_id}")

    async def send_to_driver(self, driver_id: uuid.UUID, event: dict) -> None:
        await connection_manager.broadcast(f"driver:{driver_id}", event)


driver_connections = DriverConnectionManager()
