"""Pure logic — no DB, no real network socket. `ConnectionManager` channel
subscribe/broadcast/unsubscribe (Phase 9 spec §10-12, §43-44), driven with a
fake WebSocket object instead of pytest-asyncio (this project's pytest
config runs asyncio in strict mode, so a plain `asyncio.run()` inside a sync
test avoids needing per-test markers)."""

import asyncio

from app.core.ws_manager import ConnectionManager, DriverConnectionManager


class FakeWebSocket:
    def __init__(self, *, fail: bool = False):
        self.accepted = False
        self.received: list[dict] = []
        self._fail = fail

    async def accept(self) -> None:
        self.accepted = True

    async def send_json(self, data: dict) -> None:
        if self._fail:
            raise RuntimeError("connection closed")
        self.received.append(data)


def test_broadcast_reaches_every_subscriber_of_a_channel():
    async def scenario():
        manager = ConnectionManager()
        ws_a, ws_b, ws_other = FakeWebSocket(), FakeWebSocket(), FakeWebSocket()
        for ws in (ws_a, ws_b, ws_other):
            await manager.connect(ws)
        manager.subscribe(ws_a, "order:1")
        manager.subscribe(ws_b, "order:1")
        manager.subscribe(ws_other, "order:2")

        await manager.broadcast("order:1", {"event": "X"})

        assert ws_a.received == [{"event": "X"}]
        assert ws_b.received == [{"event": "X"}]
        assert ws_other.received == []

    asyncio.run(scenario())


def test_unsubscribe_stops_further_delivery():
    async def scenario():
        manager = ConnectionManager()
        ws = FakeWebSocket()
        await manager.connect(ws)
        manager.subscribe(ws, "order:1")
        manager.unsubscribe(ws, "order:1")

        await manager.broadcast("order:1", {"event": "X"})

        assert ws.received == []
        assert manager.subscriber_count("order:1") == 0

    asyncio.run(scenario())


def test_disconnect_removes_from_every_channel():
    async def scenario():
        manager = ConnectionManager()
        ws = FakeWebSocket()
        await manager.connect(ws)
        manager.subscribe(ws, "order:1")
        manager.subscribe(ws, "user:1")

        manager.disconnect(ws)

        assert manager.subscriber_count("order:1") == 0
        assert manager.subscriber_count("user:1") == 0

    asyncio.run(scenario())


def test_broadcast_to_a_dead_socket_evicts_it_without_raising():
    async def scenario():
        manager = ConnectionManager()
        dead, alive = FakeWebSocket(fail=True), FakeWebSocket()
        await manager.connect(dead)
        await manager.connect(alive)
        manager.subscribe(dead, "order:1")
        manager.subscribe(alive, "order:1")

        await manager.broadcast("order:1", {"event": "X"})

        assert alive.received == [{"event": "X"}]
        assert manager.subscriber_count("order:1") == 1  # dead one evicted

    asyncio.run(scenario())


def test_subscribing_twice_does_not_duplicate_delivery():
    async def scenario():
        manager = ConnectionManager()
        ws = FakeWebSocket()
        await manager.connect(ws)
        manager.subscribe(ws, "order:1")
        manager.subscribe(ws, "order:1")

        await manager.broadcast("order:1", {"event": "X"})

        assert ws.received == [{"event": "X"}]  # not delivered twice

    asyncio.run(scenario())


def test_driver_connection_manager_facade_uses_driver_channel():
    async def scenario():
        import uuid

        connections = DriverConnectionManager()
        driver_id = uuid.uuid4()
        ws = FakeWebSocket()
        await connections.connect(driver_id, ws)

        await connections.send_to_driver(driver_id, {"event": "NEW_OFFER"})

        assert ws.received == [{"event": "NEW_OFFER"}]

    asyncio.run(scenario())
