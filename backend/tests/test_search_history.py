"""Buyer search-query history (Phase 12 spec §7). DB required."""

import pytest

from app.core.exceptions import SearchHistoryNotFoundError
from app.services.search_history_service import SearchHistoryService
from tests.factories import make_buyer, make_search_history


def test_record_and_list_recent(db):
    buyer = make_buyer(db)
    service = SearchHistoryService(db)

    service.record(buyer.id, "pomidor")
    service.record(buyer.id, "bodring")

    recent = service.list_recent(buyer.id)
    assert [h.query for h in recent] == ["bodring", "pomidor"]


def test_blank_query_is_not_recorded(db):
    buyer = make_buyer(db)
    service = SearchHistoryService(db)

    service.record(buyer.id, "   ")

    assert service.list_recent(buyer.id) == []


def test_delete_one_entry(db):
    buyer = make_buyer(db)
    entry = make_search_history(db, buyer, query="pomidor")

    SearchHistoryService(db).delete(buyer.id, entry.id)

    assert SearchHistoryService(db).list_recent(buyer.id) == []


def test_delete_someone_elses_entry_raises(db):
    buyer = make_buyer(db)
    other_buyer = make_buyer(db)
    entry = make_search_history(db, buyer, query="pomidor")

    with pytest.raises(SearchHistoryNotFoundError):
        SearchHistoryService(db).delete(other_buyer.id, entry.id)


def test_clear_all(db):
    buyer = make_buyer(db)
    make_search_history(db, buyer, query="pomidor")
    make_search_history(db, buyer, query="bodring")

    SearchHistoryService(db).clear(buyer.id)

    assert SearchHistoryService(db).list_recent(buyer.id) == []
