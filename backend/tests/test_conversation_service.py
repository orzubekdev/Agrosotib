"""Conversation get-or-create + participant/IDOR checks (Phase 14 spec §2-8,
§14, §113). DB required."""

import pytest

from app.core.exceptions import ChatNotAllowedError, OrderNotFoundError
from app.models.enums import ConversationParticipantRole, ConversationType, OrderStatus
from app.schemas.conversation import ConversationCreate
from app.services.conversation_service import ConversationService
from tests.factories import (
    make_address,
    make_available_driver,
    make_buyer,
    make_delivery_request,
    make_driver_assignment,
    make_farmer,
    make_order,
)


def _order_with_driver(db, **order_kwargs):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, **order_kwargs)
    delivery_request = make_delivery_request(db, order)
    driver = make_available_driver(db)
    make_driver_assignment(db, delivery_request, driver)
    return buyer, farmer, driver, order, delivery_request


def test_buyer_farmer_conversation_is_created_with_both_participants(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)

    conversation = ConversationService(db).get_or_create(
        buyer.user, ConversationCreate(type=ConversationType.BUYER_FARMER, order_id=order.id)
    )

    roles = {p.role for p in conversation.participants}
    assert roles == {ConversationParticipantRole.BUYER, ConversationParticipantRole.FARMER}


def test_get_or_create_is_idempotent_for_the_same_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    service = ConversationService(db)
    payload = ConversationCreate(type=ConversationType.BUYER_FARMER, order_id=order.id)

    first = service.get_or_create(buyer.user, payload)
    second = service.get_or_create(farmer.user, payload)

    assert first.id == second.id


def test_stranger_cannot_start_a_conversation_about_someone_elses_order(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    outsider = make_buyer(db)

    with pytest.raises(ChatNotAllowedError):
        ConversationService(db).get_or_create(
            outsider.user, ConversationCreate(type=ConversationType.BUYER_FARMER, order_id=order.id)
        )


def test_buyer_driver_conversation_requires_an_active_driver(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    make_delivery_request(db, order)  # no driver assigned yet

    with pytest.raises(OrderNotFoundError):
        ConversationService(db).get_or_create(
            buyer.user, ConversationCreate(type=ConversationType.BUYER_DRIVER, order_id=order.id)
        )


def test_buyer_driver_conversation_created_once_driver_assigned(db):
    buyer, farmer, driver, order, delivery_request = _order_with_driver(db)

    conversation = ConversationService(db).get_or_create(
        buyer.user, ConversationCreate(type=ConversationType.BUYER_DRIVER, order_id=order.id)
    )

    assert conversation.delivery_id == delivery_request.id
    roles = {p.role for p in conversation.participants}
    assert roles == {ConversationParticipantRole.BUYER, ConversationParticipantRole.DRIVER}


def test_farmer_driver_conversation_created_once_driver_assigned(db):
    buyer, farmer, driver, order, delivery_request = _order_with_driver(db)

    conversation = ConversationService(db).get_or_create(
        farmer.user, ConversationCreate(type=ConversationType.FARMER_DRIVER, order_id=order.id)
    )

    roles = {p.role for p in conversation.participants}
    assert roles == {ConversationParticipantRole.FARMER, ConversationParticipantRole.DRIVER}


def test_reassignment_swaps_the_driver_participant(db):
    """A reassigned-away driver must lose chat access, mirroring the
    established "who can see this delivery" rule (spec §113)."""
    buyer, farmer, old_driver, order, delivery_request = _order_with_driver(db)
    service = ConversationService(db)
    conversation = service.get_or_create(
        buyer.user, ConversationCreate(type=ConversationType.BUYER_DRIVER, order_id=order.id)
    )

    # Simulate reassignment: cancel the old assignment, create a new one.
    from datetime import UTC, datetime

    old_assignment = next(a for a in delivery_request.assignments if a.cancelled_at is None)
    old_assignment.cancelled_at = datetime.now(UTC)
    new_driver = make_available_driver(db)
    make_driver_assignment(db, delivery_request, new_driver)
    db.commit()

    updated = service.get_or_create(
        buyer.user, ConversationCreate(type=ConversationType.BUYER_DRIVER, order_id=order.id)
    )

    assert updated.id == conversation.id
    driver_participants = [
        p for p in updated.participants if p.role == ConversationParticipantRole.DRIVER
    ]
    assert len(driver_participants) == 1
    assert driver_participants[0].user_id == new_driver.user_id
    assert driver_participants[0].user_id != old_driver.user_id


def test_conversation_is_read_only_after_order_completed(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup, status=OrderStatus.COMPLETED)
    service = ConversationService(db)
    conversation = service.get_or_create(
        buyer.user, ConversationCreate(type=ConversationType.BUYER_FARMER, order_id=order.id)
    )

    assert service.is_writable(conversation) is False


def test_get_owned_denies_non_participant(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    conversation = ConversationService(db).get_or_create(
        buyer.user, ConversationCreate(type=ConversationType.BUYER_FARMER, order_id=order.id)
    )
    outsider = make_buyer(db)

    with pytest.raises(ChatNotAllowedError):
        ConversationService(db).get_owned(conversation.id, outsider.user)
