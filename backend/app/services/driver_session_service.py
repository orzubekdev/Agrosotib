"""Opens/closes `DriverSession` rows on ONLINE<->OFFLINE transitions (spec
§14) — called from `DriverService.set_status()`, the only place a driver's
`DriverStatus` legitimately flips between OFFLINE and AVAILABLE."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models.driver_session import DriverSession
from app.repositories.driver_session_repository import DriverSessionRepository


class DriverSessionService:
    def __init__(self, db: Session):
        self.db = db
        self.sessions = DriverSessionRepository(db)

    def open(self, driver_id: uuid.UUID) -> DriverSession:
        existing = self.sessions.get_open(driver_id)
        if existing is not None:
            return existing
        session = DriverSession(driver_id=driver_id)
        self.db.add(session)
        self.db.flush()
        return session

    def close(self, driver_id: uuid.UUID) -> DriverSession | None:
        session = self.sessions.get_open(driver_id)
        if session is None:
            return None
        now = datetime.now(UTC)
        session.ended_at = now
        session.duration_seconds = int((now - session.started_at).total_seconds())
        self.db.flush()
        return session
