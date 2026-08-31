"""Outbox row lifecycle (Phase 9 spec §6-9). `enqueue()` is called
transactionally by `EventService`, in the same commit as the domain change it
describes. `claim_batch`/`mark_processed`/`mark_failed` are called by
`workers/outbox_worker.py` (a separate, idempotent step — see that module's
docstring for why notification creation and WebSocket delivery deliberately
don't happen here).
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.enums import OutboxStatus
from app.models.outbox_event import OutboxEvent
from app.repositories.outbox_repository import OutboxEventRepository


class OutboxService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.outbox = OutboxEventRepository(db)

    def enqueue(
        self, *, event_type: str, aggregate_type: str, aggregate_id: uuid.UUID, payload: dict
    ) -> OutboxEvent:
        event = OutboxEvent(
            event_type=event_type,
            aggregate_type=aggregate_type,
            aggregate_id=aggregate_id,
            payload=payload,
            status=OutboxStatus.PENDING,
            available_at=datetime.now(UTC),
        )
        return self.outbox.create(event)

    def claim_batch(self, *, limit: int | None = None) -> list[OutboxEvent]:
        claimed = self.outbox.claim_due(
            now=datetime.now(UTC), limit=limit or self.settings.outbox_batch_size
        )
        for event in claimed:
            event.status = OutboxStatus.PROCESSING
        self.db.flush()
        return claimed

    def mark_processed(self, event: OutboxEvent) -> None:
        event.status = OutboxStatus.PROCESSED
        event.processed_at = datetime.now(UTC)
        event.last_error = None
        self.db.flush()

    def mark_failed(self, event: OutboxEvent, *, error: str) -> None:
        event.attempts += 1
        event.last_error = error[:500]
        retries = self.settings.outbox_retry_seconds_list
        if event.attempts >= self.settings.outbox_max_attempts:
            event.status = OutboxStatus.FAILED
        else:
            delay = retries[min(event.attempts - 1, len(retries) - 1)] if retries else 30
            event.status = OutboxStatus.PENDING
            event.available_at = datetime.now(UTC) + timedelta(seconds=delay)
        self.db.flush()

    def list_failed(self, *, page: int = 1, page_size: int = 20) -> tuple[list[OutboxEvent], int]:
        return self.outbox.list_failed_paginated(page=page, page_size=page_size)
