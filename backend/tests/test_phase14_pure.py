"""Pure logic — no DB, no Redis needed. Phase 14 schema validation, template
rendering, and attachment URL signing."""

import hashlib
import hmac
import time
import uuid

import pytest
from pydantic import ValidationError

from app.core.config import get_settings
from app.models.enums import (
    ComplaintCategory,
    Language,
    MessageReportReason,
    MessageType,
    NotificationType,
)
from app.schemas.announcement import AnnouncementCreate
from app.schemas.auth import PhoneChangeConfirm, SessionRead
from app.schemas.conversation import (
    ConversationCreate,
    MessageCreate,
    MessageReportCreate,
    MessageUpdate,
)
from app.schemas.notification_type_preference import NotificationTypePreferenceUpdate
from app.services.attachment_service import sign_attachment_url, verify_attachment_signature
from app.services.notification_service import CRITICAL_NOTIFICATION_TYPES
from app.services.template_service import render_template


def test_message_create_defaults_to_text():
    payload = MessageCreate(content="Salom")
    assert payload.message_type == MessageType.TEXT


def test_message_create_rejects_empty_content():
    with pytest.raises(ValidationError):
        MessageCreate(content="")


def test_message_create_caps_content_at_2000_chars():
    MessageCreate(content="a" * 2000)
    with pytest.raises(ValidationError):
        MessageCreate(content="a" * 2001)


def test_message_update_also_caps_at_2000():
    with pytest.raises(ValidationError):
        MessageUpdate(content="a" * 2001)


def test_conversation_create_requires_a_type():
    with pytest.raises(ValidationError):
        ConversationCreate()


def test_conversation_create_order_id_is_optional_at_the_schema_layer():
    """Enforcement that order_id is required for non-SUPPORT types happens
    in ConversationService, not the schema — SUPPORT never needs one."""
    payload = ConversationCreate(type="SUPPORT")
    assert payload.order_id is None


def test_message_report_reason_must_be_a_known_value():
    MessageReportCreate(reason=MessageReportReason.SPAM)
    with pytest.raises(ValidationError):
        MessageReportCreate(reason="NOT_A_REAL_REASON")


def test_announcement_create_requires_title_and_body():
    with pytest.raises(ValidationError):
        AnnouncementCreate(title="", body="x", target="ALL")


def test_notification_type_preference_update_fields_all_optional():
    payload = NotificationTypePreferenceUpdate()
    assert payload.push_enabled is None
    assert payload.email_enabled is None


def test_phone_change_confirm_requires_a_6_digit_code():
    PhoneChangeConfirm(new_phone="+998901234567", code="123456")
    with pytest.raises(ValidationError):
        PhoneChangeConfirm(new_phone="+998901234567", code="12345")


def test_session_read_never_exposes_a_token_field():
    """Structural guarantee (spec §76-77) — SessionRead's field set has no
    token_hash/refresh_token, so it's impossible to leak one even by
    accident at the API layer."""
    fields = set(SessionRead.model_fields.keys())
    assert "token_hash" not in fields
    assert "refresh_token" not in fields
    assert "id" in fields
    assert "device_info" in fields


# -- template rendering ------------------------------------------------------


def test_render_template_substitutes_known_variables():
    result = render_template(
        "Salom {{name}}, buyurtma #{{order_number}}",
        {
            "name": "Ali",
            "order_number": "123",
        },
    )
    assert result == "Salom Ali, buyurtma #123"


def test_render_template_leaves_unknown_variable_as_is():
    """Safe degradation (spec §71) — a typo'd variable name never raises,
    it just doesn't get substituted."""
    result = render_template("Hello {{unknown_var}}", {"name": "Ali"})
    assert result == "Hello {{unknown_var}}"


def test_render_template_never_evaluates_arbitrary_expressions():
    """No eval/format-string injection — a variable value containing
    template-looking syntax is inserted literally, not re-processed."""
    result = render_template("Message: {{content}}", {"content": "{{evil}}"})
    assert result == "Message: {{evil}}"


# -- attachment signed URLs --------------------------------------------------


def test_signed_attachment_url_verifies():
    attachment_id = uuid.uuid4()
    url = sign_attachment_url(attachment_id)
    assert str(attachment_id) in url

    expires = int(url.split("expires=")[1].split("&")[0])
    sig = url.split("sig=")[1]
    assert verify_attachment_signature(attachment_id, expires, sig)


def test_signed_attachment_url_rejects_tampered_signature():
    attachment_id = uuid.uuid4()
    url = sign_attachment_url(attachment_id)
    expires = int(url.split("expires=")[1].split("&")[0])

    assert verify_attachment_signature(attachment_id, expires, "0" * 64) is False


def test_signed_attachment_url_rejects_expired_link():
    attachment_id = uuid.uuid4()
    past_expiry = int(time.time()) - 10
    # Recompute the signature for a deliberately past expiry, mirroring how
    # verify_attachment_signature itself derives the expected value.
    settings = get_settings()
    sig = hmac.new(
        settings.jwt_secret_key.encode(),
        f"{attachment_id}:{past_expiry}".encode(),
        hashlib.sha256,
    ).hexdigest()

    assert verify_attachment_signature(attachment_id, past_expiry, sig) is False


def test_signed_url_for_a_different_attachment_id_does_not_verify():
    attachment_id = uuid.uuid4()
    other_id = uuid.uuid4()
    url = sign_attachment_url(attachment_id)
    expires = int(url.split("expires=")[1].split("&")[0])
    sig = url.split("sig=")[1]

    assert verify_attachment_signature(other_id, expires, sig) is False


# -- taxonomy sanity ----------------------------------------------------------


def test_critical_notification_types_are_a_subset_of_the_real_enum():
    for t in CRITICAL_NOTIFICATION_TYPES:
        assert isinstance(t, NotificationType)


def test_complaint_category_unaffected_by_phase14_additions():
    """Sanity guard that Phase 13's ComplaintCategory and Phase 14's new
    MessageReportReason — which happen to share a member name, OTHER — are
    still two independent enum *types* (the `str` mixin makes same-valued
    members compare equal by string value, which is expected and fine;
    what matters is they're never accidentally the same type)."""
    assert ComplaintCategory.OTHER.value == "OTHER"
    assert MessageReportReason.OTHER.value == "OTHER"
    assert ComplaintCategory is not MessageReportReason


def test_language_enum_has_exactly_three_values():
    assert {lang.value for lang in Language} == {"UZ", "RU", "EN"}
