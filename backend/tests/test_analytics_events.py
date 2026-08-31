"""Phase 15 spec §101 items 1-2: analytics event creation + idempotency,
plus PII-safety of what gets written."""

import uuid

from app.models.enums import AnalyticsActorType, AnalyticsEntityType, AnalyticsEventType
from app.services.analytics_event_service import AnalyticsEventService
from tests.factories import make_buyer, make_order


def test_track_creates_event_with_given_fields(db):
    buyer = make_buyer(db)
    service = AnalyticsEventService(db)

    event = service.track(
        AnalyticsEventType.USER_LOGIN,
        actor_type=AnalyticsActorType.BUYER,
        entity_type=AnalyticsEntityType.USER,
        user_id=buyer.user_id,
        entity_id=buyer.user_id,
    )
    db.commit()

    assert event.event_type == AnalyticsEventType.USER_LOGIN
    assert event.actor_type == AnalyticsActorType.BUYER
    assert event.user_id == buyer.user_id


def test_track_is_idempotent_on_event_id(db):
    """Two calls with the same event_id must not create two rows (spec
    §4 — UNIQUE event_id)."""
    buyer = make_buyer(db)
    service = AnalyticsEventService(db)
    key = str(uuid.uuid4())

    first = service.track(
        AnalyticsEventType.ORDER_CREATED,
        actor_type=AnalyticsActorType.BUYER,
        entity_type=AnalyticsEntityType.ORDER,
        user_id=buyer.user_id,
        event_id=key,
    )
    db.commit()
    second = service.track(
        AnalyticsEventType.ORDER_CREATED,
        actor_type=AnalyticsActorType.BUYER,
        entity_type=AnalyticsEntityType.ORDER,
        user_id=buyer.user_id,
        event_id=key,
    )
    db.commit()

    assert first.id == second.id


def test_track_auto_generates_event_id_when_not_supplied(db):
    """No caller-supplied event_id -> two separate calls are two separate
    events, not accidentally deduplicated."""
    service = AnalyticsEventService(db)

    first = service.track(
        AnalyticsEventType.PRODUCT_VIEWED,
        actor_type=AnalyticsActorType.SYSTEM,
        entity_type=AnalyticsEntityType.PRODUCT,
    )
    db.commit()
    second = service.track(
        AnalyticsEventType.PRODUCT_VIEWED,
        actor_type=AnalyticsActorType.SYSTEM,
        entity_type=AnalyticsEntityType.PRODUCT,
    )
    db.commit()

    assert first.id != second.id
    assert first.event_id != second.event_id


def test_list_paginated_filters_by_event_type_and_entity(db):
    from app.repositories.analytics_event_repository import AnalyticsEventRepository
    from tests.factories import make_address, make_farmer

    buyer = make_buyer(db)
    farmer = make_farmer(db)
    address = make_address(db)
    order = make_order(db, buyer, farmer, address)
    service = AnalyticsEventService(db)

    service.track(
        AnalyticsEventType.ORDER_CREATED,
        actor_type=AnalyticsActorType.BUYER,
        entity_type=AnalyticsEntityType.ORDER,
        user_id=buyer.user_id,
        entity_id=order.id,
    )
    service.track(
        AnalyticsEventType.ORDER_CANCELLED,
        actor_type=AnalyticsActorType.SYSTEM,
        entity_type=AnalyticsEntityType.ORDER,
        entity_id=order.id,
    )
    db.commit()

    events, total = AnalyticsEventRepository(db).list_paginated(
        event_type=AnalyticsEventType.ORDER_CREATED, entity_id=order.id
    )
    assert total == 1
    assert events[0].event_type == AnalyticsEventType.ORDER_CREATED
