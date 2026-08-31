"""Pure JWT encode/decode (app/core/security.py) — no DB, no Redis."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from jose import jwt as jose_jwt

from app.core.config import get_settings
from app.core.exceptions import InvalidTokenError, TokenExpiredError
from app.core.security import TokenType, create_access_token, create_refresh_token, decode_token


def test_access_token_payload_shape():
    user_id = uuid.uuid4()
    issued = create_access_token(user_id, "BUYER")

    payload = decode_token(issued.token)
    assert payload["sub"] == str(user_id)
    assert payload["role"] == "BUYER"
    assert payload["type"] == "access"
    assert payload["jti"] == issued.jti
    # no sensitive data beyond the identity claims above
    assert set(payload) == {"sub", "role", "type", "jti", "iat", "exp"}


def test_access_and_refresh_tokens_have_different_expiries():
    user_id = uuid.uuid4()
    access = create_access_token(user_id, "FARMER")
    refresh = create_refresh_token(user_id, "FARMER")

    assert access.expires_at < refresh.expires_at
    assert decode_token(access.token)["type"] == "access"
    assert decode_token(refresh.token)["type"] == "refresh"


def test_decode_rejects_wrong_expected_type():
    user_id = uuid.uuid4()
    access = create_access_token(user_id, "DRIVER")

    with pytest.raises(InvalidTokenError):
        decode_token(access.token, expected_type=TokenType.REFRESH)


def test_decode_rejects_tampered_signature():
    user_id = uuid.uuid4()
    token = create_access_token(user_id, "BUYER").token
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")

    with pytest.raises(InvalidTokenError):
        decode_token(tampered)


def test_decode_rejects_expired_token():
    settings = get_settings()
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    expired_payload = {
        "sub": str(user_id),
        "role": "BUYER",
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": now - timedelta(minutes=20),
        "exp": now - timedelta(minutes=5),
    }
    expired_token = jose_jwt.encode(
        expired_payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm
    )

    with pytest.raises(TokenExpiredError):
        decode_token(expired_token)


def test_role_can_be_none_for_a_user_who_has_not_selected_one_yet():
    user_id = uuid.uuid4()
    issued = create_access_token(user_id, None)
    payload = decode_token(issued.token)
    assert payload["role"] is None
