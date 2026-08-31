"""Outbox row lifecycle — claim/process/retry/dead-letter (Phase 9 spec
§6-9, tests #3-6). DB required."""

import uuid
from datetime import UTC, datetime, timedelta

from app.models.enums import OutboxStatus
from app.services.outbox_service import OutboxService
from tests.factories import make_outbox_event


def test_enqueue_creates_pending_row(db):
    service = OutboxService(db)
    event = service.enqueue(
        event_type="ORDER_TEST", aggregate_type="order", aggregate_id=uuid.uuid4(), payload={}
    )
    assert event.status == OutboxStatus.PENDING
    assert event.attempts == 0


def test_claim_batch_marks_processing_and_only_returns_due_rows(db):
    make_outbox_event(db, available_at=datetime.now(UTC))
    make_outbox_event(db, available_at=datetime.now(UTC) + timedelta(hours=1))  # not due yet

    claimed = OutboxService(db).claim_batch()

    assert len(claimed) == 1
    assert claimed[0].status == OutboxStatus.PROCESSING


def test_mark_processed_sets_timestamp(db):
    event = make_outbox_event(db)
    service = OutboxService(db)
    service.mark_processed(event)
    assert event.status == OutboxStatus.PROCESSED
    assert event.processed_at is not None


def test_mark_failed_schedules_retry_with_backoff(db):
    event = make_outbox_event(db)
    service = OutboxService(db)
    before = datetime.now(UTC)

    service.mark_failed(event, error="boom")

    assert event.status == OutboxStatus.PENDING
    assert event.attempts == 1
    assert event.last_error == "boom"
    first_retry_seconds = service.settings.outbox_retry_seconds_list[0]
    assert event.available_at >= before + timedelta(seconds=first_retry_seconds - 1)


def test_mark_failed_becomes_dead_letter_after_max_attempts(db):
    event = make_outbox_event(db)
    service = OutboxService(db)
    for _ in range(service.settings.outbox_max_attempts):
        service.mark_failed(event, error="boom")

    assert event.status == OutboxStatus.FAILED


def test_list_failed_only_returns_failed_rows(db):
    make_outbox_event(db, status=OutboxStatus.FAILED)
    make_outbox_event(db, status=OutboxStatus.PENDING)

    items, total = OutboxService(db).list_failed()

    assert total == 1
    assert items[0].status == OutboxStatus.FAILED
