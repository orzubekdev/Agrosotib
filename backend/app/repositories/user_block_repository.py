import uuid

from sqlalchemy import select

from app.models.user_block import UserBlock
from app.repositories.base import BaseRepository


class UserBlockRepository(BaseRepository[UserBlock]):
    model = UserBlock

    def get_pair(self, blocker_id: uuid.UUID, blocked_id: uuid.UUID) -> UserBlock | None:
        stmt = select(UserBlock).where(
            UserBlock.blocker_id == blocker_id, UserBlock.blocked_id == blocked_id
        )
        return self.db.scalars(stmt).first()

    def is_blocked(self, blocker_id: uuid.UUID, blocked_id: uuid.UUID) -> bool:
        return self.get_pair(blocker_id, blocked_id) is not None

    def list_for_user(self, blocker_id: uuid.UUID) -> list[UserBlock]:
        return list(self.db.scalars(select(UserBlock).where(UserBlock.blocker_id == blocker_id)))
