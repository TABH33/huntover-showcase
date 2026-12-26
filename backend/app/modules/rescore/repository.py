from typing import Protocol

from sqlmodel import Session, select

from app.core.errors import RescoreRunNotFoundError
from app.db.models import RescoreRun, current_time
from app.modules.rescore.schemas import RescoreRunRecord, ScoreMove


class RescoreRepository(Protocol):
    def start(self, total: int) -> RescoreRunRecord: ...

    def find_unfinished(self) -> RescoreRunRecord | None: ...

    def add_move(self, run_id: int, move: ScoreMove) -> None: ...

    def add_failure(self, run_id: int) -> None: ...

    def finish(self, run_id: int) -> None: ...

    def find_unreported(self) -> RescoreRunRecord | None: ...

    def mark_reported(self, run_id: int) -> None: ...


class SqlRescoreRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def start(self, total: int) -> RescoreRunRecord:
        row = RescoreRun(user_id=self._user_id, total=total)
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def find_unfinished(self) -> RescoreRunRecord | None:
        return self._latest(RescoreRun.finished_at.is_(None))

    def add_move(self, run_id: int, move: ScoreMove) -> None:
        row = self._get(run_id)
        row.moves = [*row.moves, move.model_dump()]
        self._save(row)

    def add_failure(self, run_id: int) -> None:
        row = self._get(run_id)
        row.failed += 1
        self._save(row)

    def finish(self, run_id: int) -> None:
        row = self._get(run_id)
        row.finished_at = current_time()
        self._save(row)

    def find_unreported(self) -> RescoreRunRecord | None:
        return self._latest(RescoreRun.finished_at.is_not(None), RescoreRun.reported_at.is_(None))

    def mark_reported(self, run_id: int) -> None:
        row = self._get(run_id)
        row.reported_at = current_time()
        self._save(row)

    def _latest(self, *conditions) -> RescoreRunRecord | None:
        query = select(RescoreRun).where(RescoreRun.user_id == self._user_id, *conditions)
        row = self._session.exec(query.order_by(RescoreRun.id.desc())).first()
        return None if row is None else self._present(row)

    def _get(self, run_id: int) -> RescoreRun:
        row = self._session.get(RescoreRun, run_id)
        if row is None or row.user_id != self._user_id:
            raise RescoreRunNotFoundError(run_id)
        return row

    def _save(self, row: RescoreRun) -> None:
        self._session.add(row)
        self._session.commit()

    @staticmethod
    def _present(row: RescoreRun) -> RescoreRunRecord:
        return RescoreRunRecord(
            id=row.id,
            total=row.total,
            failed=row.failed,
            moves=[ScoreMove(**move) for move in row.moves],
            started_at=row.started_at,
            finished_at=row.finished_at,
            reported_at=row.reported_at,
        )
