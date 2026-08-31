"""Event system + outbox creation (Phase 9 spec §3-9, §13, §45, tests
#1-3). DB required."""

from app.models.enums import OrderStatus
from app.repositories.order_event_repository import OrderEventRepository
from app.services.order_status_service import OrderStatusService
from tests.factories import make_address, make_buyer, make_farmer, make_order


def _order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    return make_order(db, buyer, farmer, pickup)


def test_transition_creates_exactly_one_order_event(db):
    order = _order(db)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)

    events = OrderEventRepository(db).list_for_order(order.id)
    assert len(events) == 1
    assert events[0].event_type == "ORDER_CONFIRMED"
    assert events[0].payload["status"] == "CONFIRMED"


def test_transition_creates_matching_outbox_row(db):
    order = _order(db)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)

    # Not FAILED yet — it's PENDING right after creation — assert via a
    # direct query instead of the failed-only helper.
    from sqlalchemy import select

    from app.models.outbox_event import OutboxEvent

    rows = list(db.scalars(select(OutboxEvent).where(OutboxEvent.aggregate_id == order.id)))
    assert len(rows) == 1
    assert rows[0].event_type == "ORDER_CONFIRMED"
    assert rows[0].aggregate_type == "order"
    assert rows[0].status.value == "PENDING"


def test_event_ids_are_unique_across_transitions(db):
    order = _order(db)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    OrderStatusService(db).transition(order, OrderStatus.FARMER_ACCEPTED, changed_by_user_id=None)

    events = OrderEventRepository(db).list_for_order(order.id)
    ids = {e.id for e in events}
    assert len(ids) == len(events) == 2


def test_rolled_back_transition_leaves_no_event(db):
    order = _order(db)
    OrderStatusService(db).transition(order, OrderStatus.CONFIRMED, changed_by_user_id=None)
    db.rollback()

    events = OrderEventRepository(db).list_for_order(order.id)
    assert events == []


def test_event_metadata_is_stored_in_payload(db):
    order = _order(db)
    OrderStatusService(db).transition(
        order,
        OrderStatus.CONFIRMED,
        changed_by_user_id=None,
        event_metadata={"driver": {"name": "Ali"}},
    )
    events = OrderEventRepository(db).list_for_order(order.id)
    assert events[0].payload["driver"] == {"name": "Ali"}
