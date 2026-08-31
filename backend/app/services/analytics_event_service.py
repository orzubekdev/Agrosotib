"""Writes to `analytics_events` (spec §2-4). `track()` is called inline, in
the same transaction as the domain action it records — deliberately, so an
event can never exist without the thing it describes actually having
happened (and vice versa: if the caller's transaction rolls back, the event
never landed either). A duplicate `event_id` is idempotent-safe via a
SAVEPOINT (`begin_nested`) around the insert, so a retried call embedded deep
inside another service's transaction can't poison that caller's unrelated
pending writes — it just quietly returns the existing row instead.

PII rule (spec §86-87): `metadata` must never carry a password, OTP,
payment credential, or chat message body — every call site in this codebase
passes only ids, enum values, counts, and amounts. This is a code-review
discipline, not something this service can enforce mechanically.
"""

import uuid

from sqlalchemy.orm import Session

from app.models.analytics_event import AnalyticsEvent
from app.models.enums import AnalyticsActorType, AnalyticsEntityType, AnalyticsEventType
from app.repositories.analytics_event_repository import AnalyticsEventRepository


class AnalyticsEventService:
    def __init__(self, db: Session):
        self.db = db
        self.events = AnalyticsEventRepository(db)

    def track(
        self,
        event_type: AnalyticsEventType,
        *,
        actor_type: AnalyticsActorType,
        entity_type: AnalyticsEntityType,
        user_id: uuid.UUID | None = None,
        entity_id: uuid.UUID | None = None,
        metadata: dict | None = None,
        event_id: str | None = None,
    ) -> AnalyticsEvent:
        """Returns the (possibly pre-existing) `AnalyticsEvent` row. Never
        raises on a duplicate `event_id` — analytics tracking is a
        best-effort side channel, not something a caller's primary
        operation should ever fail because of."""
        key = event_id or str(uuid.uuid4())
        existing = self.events.get_by_event_id(key)
        if existing is not None:
            return existing

        event = AnalyticsEvent(
            event_id=key,
            event_type=event_type,
            user_id=user_id,
            actor_type=actor_type,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata_=metadata,
        )
        try:
            with self.db.begin_nested():
                self.db.add(event)
                self.db.flush()
        except Exception:
            existing = self.events.get_by_event_id(key)
            if existing is not None:
                return existing
            raise
        return event
