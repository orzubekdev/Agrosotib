from sqlalchemy import select

from app.models.ai_query_log import AIQueryLog
from app.repositories.base import BaseRepository


class AIQueryLogRepository(BaseRepository[AIQueryLog]):
    model = AIQueryLog

    def list_recent(self, *, limit: int = 50) -> list[AIQueryLog]:
        return list(
            self.db.scalars(select(AIQueryLog).order_by(AIQueryLog.created_at.desc()).limit(limit))
        )
