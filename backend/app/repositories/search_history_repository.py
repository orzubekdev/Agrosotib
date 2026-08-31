import uuid

from sqlalchemy import select

from app.models.search_history import SearchHistory
from app.repositories.base import BaseRepository


class SearchHistoryRepository(BaseRepository[SearchHistory]):
    model = SearchHistory

    def list_recent(self, buyer_id: uuid.UUID, *, limit: int = 10) -> list[SearchHistory]:
        return list(
            self.db.scalars(
                select(SearchHistory)
                .where(SearchHistory.buyer_id == buyer_id)
                .order_by(SearchHistory.created_at.desc())
                .limit(limit)
            )
        )

    def get_owned(self, history_id: uuid.UUID, buyer_id: uuid.UUID) -> SearchHistory | None:
        return self.db.scalars(
            select(SearchHistory).where(
                SearchHistory.id == history_id, SearchHistory.buyer_id == buyer_id
            )
        ).first()

    def delete_all(self, buyer_id: uuid.UUID) -> None:
        for row in self.db.scalars(select(SearchHistory).where(SearchHistory.buyer_id == buyer_id)):
            self.db.delete(row)
