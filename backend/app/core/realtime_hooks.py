"""Wires `EventService`'s buffered broadcasts to the WebSocket layer, exactly
once per commit, only for a transaction that actually committed (Phase 9
spec §5 — "Transaction rollback bo'lsa event yuborilmasin").

`EventService` stores `(channel, event_dict)` pairs on `Session.info` instead
of broadcasting immediately, because broadcasting before commit would push an
event for a change that might still roll back. Registering this listener
once, globally, on the SQLAlchemy `Session` class means no service or route
handler needs to remember an extra "now flush the realtime events" step —
every commit made through any session in this process drains its own buffer.
"""

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.ws_manager import broadcast_threadsafe

_PENDING_BROADCASTS_KEY = "_pending_broadcasts"


def _flush_pending_broadcasts(session: Session) -> None:
    pending = session.info.pop(_PENDING_BROADCASTS_KEY, None)
    if not pending:
        return
    for channel, payload in pending:
        broadcast_threadsafe(channel, payload)


_registered = False


def register() -> None:
    global _registered
    if _registered:
        return
    event.listen(Session, "after_commit", _flush_pending_broadcasts)
    _registered = True
