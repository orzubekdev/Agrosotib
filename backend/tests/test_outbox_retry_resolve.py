"""Admin retry/resolve on dead-lettered outbox events (Phase 11 spec §43,
tests #29). DB required."""

from app.models.enums import OutboxStatus
from app.repositories.outbox_repository import OutboxEventRepository
from tests.factories import make_outbox_event


def test_retry_resets_a_failed_event_to_pending(db):
    event = make_outbox_event(db, status=OutboxStatus.FAILED, attempts=4, last_error="boom")
    db.commit()
    repo = OutboxEventRepository(db)
    retried = repo.retry(event)
    assert retried.status == OutboxStatus.PENDING
    assert retried.attempts == 0
    assert retried.last_error is None


def test_resolve_sets_resolved_at_without_changing_status(db):
    event = make_outbox_event(db, status=OutboxStatus.FAILED)
    db.commit()
    repo = OutboxEventRepository(db)
    resolved = repo.resolve(event)
    assert resolved.resolved_at is not None
    assert resolved.status == OutboxStatus.FAILED


def test_list_failed_paginated_excludes_resolved_by_default(db):
    unresolved = make_outbox_event(db, status=OutboxStatus.FAILED)
    resolved = make_outbox_event(db, status=OutboxStatus.FAILED)
    db.commit()
    repo = OutboxEventRepository(db)
    repo.resolve(resolved)
    db.commit()

    items, total = repo.list_failed_paginated(page=1, page_size=20)
    ids = {e.id for e in items}
    assert unresolved.id in ids
    assert resolved.id not in ids


def test_list_failed_paginated_can_include_resolved(db):
    resolved = make_outbox_event(db, status=OutboxStatus.FAILED)
    db.commit()
    repo = OutboxEventRepository(db)
    repo.resolve(resolved)
    db.commit()

    items, total = repo.list_failed_paginated(include_resolved=True, page=1, page_size=20)
    assert any(e.id == resolved.id for e in items)
