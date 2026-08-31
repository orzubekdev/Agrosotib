"""Generic hashed-token issue/verify (Phase 14 spec §73-74) — shared by
marketplace-user email verification and AdminUser password reset. Same
shape as the OTP hashing/pickup-code/delivery-code pattern already used
throughout this codebase: a random token is generated, only its SHA-256
hash is ever persisted, and it's single-use (`used_at`) with an expiry.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import EmailTokenExpiredError, InvalidEmailTokenError
from app.models.email_token import EmailToken
from app.models.enums import EmailTokenPurpose
from app.repositories.email_token_repository import EmailTokenRepository


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class EmailTokenService:
    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()
        self.tokens = EmailTokenRepository(db)

    def issue(
        self,
        purpose: EmailTokenPurpose,
        *,
        user_id: uuid.UUID | None = None,
        admin_user_id: uuid.UUID | None = None,
    ) -> str:
        raw_token = secrets.token_urlsafe(32)
        entry = EmailToken(
            user_id=user_id,
            admin_user_id=admin_user_id,
            purpose=purpose,
            token_hash=_hash_token(raw_token),
            expires_at=datetime.now(UTC)
            + timedelta(minutes=self.settings.email_token_expire_minutes),
        )
        self.db.add(entry)
        self.db.commit()
        return raw_token

    def consume(self, purpose: EmailTokenPurpose, raw_token: str) -> EmailToken:
        """Raises InvalidEmailTokenError / EmailTokenExpiredError. Marks the
        token used (single-use) and returns the row on success — the
        caller reads `user_id`/`admin_user_id` off it to know whose flow
        this was."""
        entry = self.tokens.get_by_hash(_hash_token(raw_token))
        if entry is None or entry.purpose != purpose:
            raise InvalidEmailTokenError("Invalid token")
        if entry.used_at is not None:
            raise InvalidEmailTokenError("This token was already used")
        if entry.expires_at < datetime.now(UTC):
            raise EmailTokenExpiredError("This token has expired")

        entry.used_at = datetime.now(UTC)
        self.db.commit()
        return entry
