import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlmodel import Session, select

from app.adapters.web_search import SearchHit, WebSearch
from app.core.errors import WebSearchError
from app.db.models import SearchCacheRecord, current_time


class SearchStore(Protocol):
    def find_since(self, query_key: str, since: datetime) -> list[SearchHit] | None: ...

    def save(self, query_key: str, hits: list[SearchHit], moment: datetime) -> None: ...

    def count_since(self, since: datetime) -> int: ...


class SqlSearchStore:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def find_since(self, query_key: str, since: datetime) -> list[SearchHit] | None:
        row = self._session.exec(
            select(SearchCacheRecord)
            .where(
                SearchCacheRecord.user_id == self._user_id,
                SearchCacheRecord.query_key == query_key,
                SearchCacheRecord.created_at >= since,
            )
            .order_by(SearchCacheRecord.created_at.desc())
        ).first()
        return None if row is None else [SearchHit(**item) for item in json.loads(row.hits)]

    def save(self, query_key: str, hits: list[SearchHit], moment: datetime) -> None:
        self._session.add(
            SearchCacheRecord(
                user_id=self._user_id,
                query_key=query_key,
                hits=json.dumps([hit.__dict__ for hit in hits]),
                created_at=moment,
            )
        )
        self._session.commit()

    def count_since(self, since: datetime) -> int:
        rows = self._session.exec(
            select(SearchCacheRecord.id).where(
                SearchCacheRecord.user_id == self._user_id, SearchCacheRecord.created_at >= since
            )
        )
        return len(rows.all())


@dataclass(frozen=True)
class SearchAllowance:
    daily_cap: int
    cache_days: int
    now: Callable[[], datetime] = current_time


class BudgetedSearch:
    """Caches results per query and refuses new searches once today's allowance is used."""

    def __init__(self, inner: WebSearch, store: SearchStore, allowance: SearchAllowance) -> None:
        self._inner = inner
        self._store = store
        self._allowance = allowance

    def search(self, query: str) -> list[SearchHit]:
        key = " ".join(query.lower().split())
        moment = self._allowance.now()
        since = moment - timedelta(days=self._allowance.cache_days)
        cached = self._store.find_since(key, since)
        if cached is not None:
            return cached
        if self.searches_today() >= self._allowance.daily_cap:
            raise WebSearchError("The daily search allowance is used up.")
        hits = self._inner.search(query)
        self._store.save(key, hits, moment)
        return hits

    def searches_today(self) -> int:
        today = self._allowance.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return self._store.count_since(today)
