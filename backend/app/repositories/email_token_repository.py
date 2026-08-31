from sqlalchemy import select

from app.models.email_token import EmailToken
from app.repositories.base import BaseRepository


class EmailTokenRepository(BaseRepository[EmailToken]):
    model = EmailToken

    def get_by_hash(self, token_hash: str) -> EmailToken | None:
        return self.db.scalars(
            select(EmailToken).where(EmailToken.token_hash == token_hash)
        ).first()
