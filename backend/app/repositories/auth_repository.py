import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update

from app.models.refresh_token import RefreshToken
from app.repositories.base import BaseRepository


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        return self.db.scalars(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        ).first()

    def get_valid_by_hash(self, token_hash: str) -> RefreshToken | None:
        """A row that hasn't been revoked and hasn't expired yet."""
        now = datetime.now(UTC)
        return self.db.scalars(
            select(RefreshToken).where(
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
        ).first()

    def revoke(self, refresh_token: RefreshToken) -> None:
        refresh_token.revoked_at = datetime.now(UTC)
        self.db.flush()

    def list_active_for_user(self, user_id: uuid.UUID) -> list[RefreshToken]:
        """Session list (Phase 14 spec §76-77) — every still-valid session,
        newest first. `token_hash` itself is never exposed past this layer
        (the schema deliberately omits it)."""
        now = datetime.now(UTC)
        stmt = (
            select(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .order_by(RefreshToken.created_at.desc())
        )
        return list(self.db.scalars(stmt))

    def get_owned(self, session_id: uuid.UUID, user_id: uuid.UUID) -> RefreshToken | None:
        return self.db.scalars(
            select(RefreshToken).where(
                RefreshToken.id == session_id, RefreshToken.user_id == user_id
            )
        ).first()

    def revoke_all_for_user(self, user_id: uuid.UUID) -> int:
        result = self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        self.db.flush()
        return result.rowcount or 0
