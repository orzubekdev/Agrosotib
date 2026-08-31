"""Pure logic — no DB needed. Admin JWT token typing (spec §1, §66) and
password hashing (spec §66's brute-force-adjacent groundwork)."""

import uuid

import pytest

from app.core.exceptions import InvalidTokenError
from app.core.passwords import hash_password, verify_password
from app.core.security import (
    TokenType,
    create_access_token,
    create_admin_access_token,
    create_admin_refresh_token,
    decode_token,
)


def test_admin_access_token_has_the_admin_type():
    token = create_admin_access_token(uuid.uuid4(), "SUPER_ADMIN")
    payload = decode_token(token.token, expected_type=TokenType.ADMIN_ACCESS)
    assert payload["type"] == TokenType.ADMIN_ACCESS.value
    assert payload["role"] == "SUPER_ADMIN"


def test_admin_refresh_token_has_the_admin_refresh_type():
    token = create_admin_refresh_token(uuid.uuid4(), "ADMIN")
    payload = decode_token(token.token, expected_type=TokenType.ADMIN_REFRESH)
    assert payload["type"] == TokenType.ADMIN_REFRESH.value


def test_a_regular_access_token_is_rejected_as_an_admin_access_token():
    """A marketplace user's own access token must never pass as an admin
    token — the two token families are typed distinctly precisely so this
    can never happen by accident."""
    token = create_access_token(uuid.uuid4(), "FARMER")
    with pytest.raises(InvalidTokenError):
        decode_token(token.token, expected_type=TokenType.ADMIN_ACCESS)


def test_an_admin_access_token_is_rejected_as_a_regular_access_token():
    token = create_admin_access_token(uuid.uuid4(), "ADMIN")
    with pytest.raises(InvalidTokenError):
        decode_token(token.token, expected_type=TokenType.ACCESS)


def test_decode_without_expected_type_accepts_either_family():
    """`get_current_admin_principal` deliberately decodes without
    `expected_type` so it can branch on `payload["type"]` itself — this is
    the one legitimate place both families are accepted."""
    regular = create_access_token(uuid.uuid4(), "FARMER")
    admin = create_admin_access_token(uuid.uuid4(), "ADMIN")
    assert decode_token(regular.token)["type"] == TokenType.ACCESS.value
    assert decode_token(admin.token)["type"] == TokenType.ADMIN_ACCESS.value


def test_password_hash_roundtrip():
    hashed = hash_password("Sup3rSecret!")
    assert verify_password("Sup3rSecret!", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_password_hash_is_not_the_plaintext():
    hashed = hash_password("Sup3rSecret!")
    assert hashed != "Sup3rSecret!"
    assert hashed.startswith("$2b$")
