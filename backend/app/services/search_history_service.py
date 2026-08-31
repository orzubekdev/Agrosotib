"""Buyer search-query history (Phase 12 spec §7) — a best-effort log, never
something a search request should fail over."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import SearchHistoryNotFoundError
from app.models.search_history import SearchHistory
from app.repositories.search_history_repository import SearchHistoryRepository


class SearchHistoryService:
    def __init__(self, db: Session):
        self.db = db
        self.history = SearchHistoryRepository(db)

    def record(self, buyer_id: uuid.UUID, query: str, *, result_count: int | None = None) -> None:
        query = query.strip()
        if not query:
            return
        self.history.create(
            SearchHistory(buyer_id=buyer_id, query=query[:255], result_count=result_count)
        )
        self.db.commit()

    def list_recent(self, buyer_id: uuid.UUID, *, limit: int = 10) -> list[SearchHistory]:
        return self.history.list_recent(buyer_id, limit=limit)

    def delete(self, buyer_id: uuid.UUID, history_id: uuid.UUID) -> None:
        row = self.history.get_owned(history_id, buyer_id)
        if row is None:
            raise SearchHistoryNotFoundError("Search history entry not found")
        self.history.delete(row)
        self.db.commit()

    def clear(self, buyer_id: uuid.UUID) -> None:
        self.history.delete_all(buyer_id)
        self.db.commit()
