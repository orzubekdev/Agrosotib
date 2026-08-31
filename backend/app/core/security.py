"""Low-level JWT encode/decode. No database or Redis access here — pure
crypto so it's trivially unit-testable (tests/test_token_service.py)."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from app.core.config import get_settings
from app.core.exceptions import InvalidTokenError, TokenExpiredError

settings = get_settings()


class TokenType(StrEnum):
    ACCESS = "access"
    REFRESH = "refresh"
    # Phase 11 — issued by /admin/auth/login, distinct from the marketplace
    # user token types above so the two auth systems can never be confused
    # for one another by `decode_token`'s `expected_type` check.
    ADMIN_ACCESS = "admin_access"
    ADMIN_REFRESH = "admin_refresh"


@dataclass
class IssuedToken:
    token: str
    jti: str
    expires_at: datetime


def _create_token(
    user_id: uuid.UUID, role: str | None, token_type: TokenType, expires_delta: timedelta
) -> IssuedToken:
    now = datetime.now(UTC)
    expires_at = now + expires_delta
    jti = str(uuid.uuid4())
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": token_type.value,
        "jti": jti,
        "iat": now,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return IssuedToken(token=token, jti=jti, expires_at=expires_at)


def create_access_token(user_id: uuid.UUID, role: str | None) -> IssuedToken:
    return _create_token(
        user_id, role, TokenType.ACCESS, timedelta(minutes=settings.jwt_access_token_expire_minutes)
    )


def create_refresh_token(user_id: uuid.UUID, role: str | None) -> IssuedToken:
    return _create_token(
        user_id, role, TokenType.REFRESH, timedelta(days=settings.jwt_refresh_token_expire_days)
    )


def create_admin_access_token(admin_user_id: uuid.UUID, role_name: str | None) -> IssuedToken:
    """`sub` is the `admin_users.id`, not `users.id` — see
    `core/dependencies.py::get_current_admin_principal` for how this is
    resolved back to a `User`."""
    return _create_token(
        admin_user_id,
        role_name,
        TokenType.ADMIN_ACCESS,
        timedelta(minutes=settings.admin_access_token_expire_minutes),
    )


def create_admin_refresh_token(admin_user_id: uuid.UUID, role_name: str | None) -> IssuedToken:
    return _create_token(
        admin_user_id,
        role_name,
        TokenType.ADMIN_REFRESH,
        timedelta(days=settings.admin_refresh_token_expire_days),
    )


def decode_token(token: str, *, expected_type: TokenType | None = None) -> dict:
    """Raises TokenExpiredError / InvalidTokenError — never a raw jose error."""
    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except ExpiredSignatureError as exc:
        raise TokenExpiredError("Token expired") from exc
    except JWTError as exc:
        raise InvalidTokenError("Token is invalid") from exc

    if expected_type is not None and payload.get("type") != expected_type.value:
        raise InvalidTokenError("Unexpected token type")
    return payload
