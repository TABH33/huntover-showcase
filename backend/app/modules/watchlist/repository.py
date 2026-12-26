from datetime import datetime
from typing import Protocol

from sqlmodel import Session, select

from app.db.models import WatchedCompany
from app.modules.watchlist.schemas import BoardMatch, WatchedCompanyRecord


class WatchlistRepository(Protocol):
    def add(self, name: str, board: BoardMatch) -> WatchedCompanyRecord: ...

    def find_by_name(self, name: str) -> WatchedCompanyRecord | None: ...

    def list_all(self) -> list[WatchedCompanyRecord]: ...

    def remove(self, company_id: int) -> bool: ...

    def record_fetch(self, company_id: int, moment: datetime, job_count: int) -> None: ...

    def defer_fetch(self, company_id: int, until: datetime) -> None: ...


class SqlWatchlistRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def add(self, name: str, board: BoardMatch) -> WatchedCompanyRecord:
        row = WatchedCompany(user_id=self._user_id, name=name, ats=board.ats, slug=board.slug)
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def find_by_name(self, name: str) -> WatchedCompanyRecord | None:
        rows = self._session.exec(self._select_owned())
        found = next((row for row in rows if row.name.lower() == name.lower()), None)
        return None if found is None else self._present(found)

    def list_all(self) -> list[WatchedCompanyRecord]:
        rows = self._session.exec(self._select_owned().order_by(WatchedCompany.id))
        return [self._present(row) for row in rows]

    def remove(self, company_id: int) -> bool:
        row = self._session.exec(
            self._select_owned().where(WatchedCompany.id == company_id)
        ).first()
        if row is None:
            return False
        self._session.delete(row)
        self._session.commit()
        return True

    def record_fetch(self, company_id: int, moment: datetime, job_count: int) -> None:
        row = self._session.exec(
            self._select_owned().where(WatchedCompany.id == company_id)
        ).first()
        if row is None:
            return
        row.last_fetched_at = moment
        row.last_job_count = job_count
        row.retry_after = None
        self._session.add(row)
        self._session.commit()

    def defer_fetch(self, company_id: int, until: datetime) -> None:
        row = self._session.exec(
            self._select_owned().where(WatchedCompany.id == company_id)
        ).first()
        if row is None:
            return
        row.retry_after = until
        self._session.add(row)
        self._session.commit()

    def _select_owned(self):
        return select(WatchedCompany).where(WatchedCompany.user_id == self._user_id)

    @staticmethod
    def _present(row: WatchedCompany) -> WatchedCompanyRecord:
        return WatchedCompanyRecord.model_validate(row, from_attributes=True)
