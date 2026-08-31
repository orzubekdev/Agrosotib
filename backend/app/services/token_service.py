"""Issues, rotates, and revokes access/refresh token pairs. Combines the pure
JWT helpers in app/core/security.py with refresh-token persistence — the
raw refresh JWT is only ever returned to the client once; the database keeps
its SHA-256 hash (app/models/refresh_token.py)."""

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.exceptions import InvalidRefreshTokenError
from app.core.security import TokenType, create_access_token, create_refresh_token, decode_token
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.auth_repository import RefreshTokenRepository


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: int


class TokenService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = RefreshTokenRepository(db)

    def issue_pair(
        self, user: User, *, device_info: str | None = None, ip_address: str | None = None
    ) -> TokenPair:
        role = user.role.value if user.role else None
        access = create_access_token(user.id, role)
        refresh = create_refresh_token(user.id, role)

        self.repo.create(
            RefreshToken(
                user_id=user.id,
                token_hash=_hash_token(refresh.token),
                jti=refresh.jti,
                expires_at=refresh.expires_at,
                device_info=device_info,
                ip_address=ip_address,
            )
        )

        return TokenPair(
            access_token=access.token,
            refresh_token=refresh.token,
            expires_in=int((access.expires_at - datetime.now(UTC)).total_seconds()),
        )

    def rotate(
        self,
        raw_refresh_token: str,
        *,
        device_info: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[TokenPair, User]:
        """Validates the JWT signature/expiry *and* that the DB row backing it
        is still live, revokes that row, and issues a brand-new pair —
        refresh token rotation (Phase 3 spec §7)."""
        decode_token(raw_refresh_token, expected_type=TokenType.REFRESH)  # signature/expiry check

        existing = self.repo.get_valid_by_hash(_hash_token(raw_refresh_token))
        if existing is None:
            raise InvalidRefreshTokenError("Refresh token is invalid, expired, or already used")

        user = existing.user
        self.repo.revoke(existing)
        pair = self.issue_pair(user, device_info=device_info, ip_address=ip_address)
        return pair, user

    def revoke(self, raw_refresh_token: str) -> None:
        existing = self.repo.get_by_hash(_hash_token(raw_refresh_token))
        if existing is not None and existing.revoked_at is None:
            self.repo.revoke(existing)

    def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        return self.repo.revoke_all_for_user(user_id)
