"""Message send/edit/delete/report/block/idempotency (Phase 14 spec §6-7,
§9, §20-23, §80-85, §104, §112-113). DB required."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    ChatNotAllowedError,
    ConversationClosedError,
    MessageEditNotAllowedError,
    MessageRateLimitError,
    UnsafeContentError,
    UserBlockedError,
)
from app.models.enums import ConversationParticipantRole, ConversationType, MessageType, OrderStatus
from app.schemas.conversation import MessageCreate, MessageReportCreate, MessageUpdate
from app.services.message_service import MessageService
from tests.factories import (
    make_address,
    make_buyer,
    make_conversation_with_participants,
    make_farmer,
    make_message,
    make_order,
    make_user_block,
)


def _conversation(db):
    buyer = make_buyer(db)
    farmer = make_farmer(db)
    pickup = make_address(db)
    order = make_order(db, buyer, farmer, pickup)
    conversation = make_conversation_with_participants(
        db,
        buyer.user,
        ConversationParticipantRole.BUYER,
        farmer.user,
        ConversationParticipantRole.FARMER,
        type=ConversationType.BUYER_FARMER,
        order_id=order.id,
    )
    return buyer, farmer, order, conversation


def test_buyer_can_send_a_message_and_farmer_sees_it(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    service = MessageService(db, fake_redis)

    message, created = service.send(conversation, buyer.user, MessageCreate(content="Salom"))

    assert created is True
    assert message.sender_id == buyer.user.id
    history = service.list_messages(conversation, farmer.user, before=None)
    assert len(history) == 1


def test_stranger_cannot_send_a_message(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    outsider = make_buyer(db)
    service = MessageService(db, fake_redis)

    with pytest.raises(ChatNotAllowedError):
        service.send(conversation, outsider.user, MessageCreate(content="hi"))


def test_message_is_rejected_once_order_is_completed(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    order.status = OrderStatus.COMPLETED
    db.commit()
    service = MessageService(db, fake_redis)

    with pytest.raises(ConversationClosedError):
        service.send(conversation, buyer.user, MessageCreate(content="hi"))


def test_javascript_scheme_is_rejected(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    service = MessageService(db, fake_redis)

    with pytest.raises(UnsafeContentError):
        service.send(conversation, buyer.user, MessageCreate(content="click javascript:alert(1)"))


def test_plain_https_link_is_allowed(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    service = MessageService(db, fake_redis)

    message, _created = service.send(
        conversation, buyer.user, MessageCreate(content="See https://example.com")
    )
    assert "https://example.com" in message.content


def test_retried_send_with_same_client_message_id_returns_original(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    service = MessageService(db, fake_redis)
    payload = MessageCreate(content="Salom", client_message_id="abc-123")

    first, created_first = service.send(conversation, buyer.user, payload)
    second, created_second = service.send(conversation, buyer.user, payload)

    assert first.id == second.id
    assert created_first is True
    assert created_second is False


def test_blocked_sender_cannot_message_a_non_order_conversation(db, fake_redis):
    """The block override only applies while an order is genuinely active
    (spec §23) — a SUPPORT-style conversation with no order at all has
    nothing to override, so a block there is absolute."""
    buyer = make_buyer(db)
    other_buyer = make_buyer(db)
    conversation = make_conversation_with_participants(
        db,
        buyer.user,
        ConversationParticipantRole.BUYER,
        other_buyer.user,
        ConversationParticipantRole.BUYER,
        type=ConversationType.SUPPORT,
    )
    make_user_block(db, other_buyer.user, buyer.user)
    db.commit()
    service = MessageService(db, fake_redis)

    with pytest.raises(UserBlockedError):
        service.send(conversation, buyer.user, MessageCreate(content="hi"))


def test_block_does_not_prevent_messaging_while_order_is_active(db, fake_redis):
    """Business-rule override (spec §23) — a block can't sever the only
    channel for a still-live transaction."""
    buyer, farmer, order, conversation = _conversation(db)
    make_user_block(db, farmer.user, buyer.user)
    db.commit()
    service = MessageService(db, fake_redis)

    message, _created = service.send(conversation, buyer.user, MessageCreate(content="hi"))
    assert message.content == "hi"


def test_sender_can_edit_within_the_edit_window(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    message = make_message(db, conversation, buyer.user, content="Typo")
    service = MessageService(db, fake_redis)

    edited = service.edit(conversation, message.id, buyer.user, MessageUpdate(content="Fixed"))

    assert edited.content == "Fixed"
    assert edited.edited_at is not None


def test_edit_window_expired_is_rejected(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    message = make_message(
        db,
        conversation,
        buyer.user,
        content="Old",
        created_at=datetime.now(UTC) - timedelta(hours=1),
    )
    service = MessageService(db, fake_redis)

    with pytest.raises(MessageEditNotAllowedError):
        service.edit(conversation, message.id, buyer.user, MessageUpdate(content="New"))


def test_only_sender_can_edit(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    message = make_message(db, conversation, buyer.user, content="Mine")
    service = MessageService(db, fake_redis)

    with pytest.raises(MessageEditNotAllowedError):
        service.edit(conversation, message.id, farmer.user, MessageUpdate(content="Hijacked"))


def test_image_message_cannot_be_edited(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    message = make_message(
        db, conversation, buyer.user, content="photo", message_type=MessageType.IMAGE
    )
    service = MessageService(db, fake_redis)

    with pytest.raises(MessageEditNotAllowedError):
        service.edit(conversation, message.id, buyer.user, MessageUpdate(content="new caption"))


def test_delete_is_soft_and_clears_content_in_the_read_view(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    message = make_message(db, conversation, buyer.user, content="Oops")
    service = MessageService(db, fake_redis)

    deleted = service.delete(conversation, message.id, buyer.user)

    assert deleted.deleted_at is not None
    assert deleted.content == "Oops"  # underlying row keeps content — soft delete
    read = service.to_read(deleted, conversation, farmer.user.id)
    assert read.content == ""  # read view clears it


def test_report_a_message(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    message = make_message(db, conversation, buyer.user, content="spam spam spam")
    service = MessageService(db, fake_redis)

    report = service.report(
        conversation, message.id, farmer.user, MessageReportCreate(reason="SPAM")
    )

    assert report.message_id == message.id
    assert report.reporter_id == farmer.user.id


def test_rate_limit_blocks_rapid_fire_messages(db, fake_redis):
    buyer, farmer, order, conversation = _conversation(db)
    service = MessageService(db, fake_redis)
    limit = get_settings().chat_rate_limit_per_minute

    for i in range(limit):
        service.send(conversation, buyer.user, MessageCreate(content=f"msg {i}"))

    with pytest.raises(MessageRateLimitError):
        service.send(conversation, buyer.user, MessageCreate(content="one too many"))
