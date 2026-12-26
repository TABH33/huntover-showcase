from datetime import UTC, datetime
from typing import Protocol
from uuid import uuid4

from sqlmodel import Session, select

from app.db.models import MailConnection, Profile, SyncRun, current_time
from app.modules.email_watcher import SyncReport
from app.modules.scheduler.schemas import RunStatus, SyncRunView

ACTIVE_STATUSES = (RunStatus.QUEUED, RunStatus.RUNNING)


class SyncRunStore(Protocol):
    def create(self) -> SyncRunView: ...

    def find(self, run_id: str) -> SyncRunView | None: ...

    def find_active(self) -> SyncRunView | None: ...

    def save_progress(self, run_id: str, status: RunStatus, report: SyncReport) -> None: ...

    def save_failure(self, run_id: str, error: str) -> None: ...


class SqlSyncRunStore:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def create(self) -> SyncRunView:
        row = SyncRun(
            id=uuid4().hex,
            user_id=self._user_id,
            status=RunStatus.QUEUED,
            report=SyncReport().model_dump(mode="json"),
        )
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def find(self, run_id: str) -> SyncRunView | None:
        row = self._find_row(run_id)
        return None if row is None else self._present(row)

    def find_active(self) -> SyncRunView | None:
        row = self._session.exec(
            select(SyncRun)
            .where(SyncRun.user_id == self._user_id, SyncRun.status.in_(ACTIVE_STATUSES))
            .order_by(SyncRun.created_at.desc())
        ).first()
        return None if row is None else self._present(row)

    def save_progress(self, run_id: str, status: RunStatus, report: SyncReport) -> None:
        row = self._find_row(run_id)
        if row is None:
            return
        row.status = status
        row.report = report.model_dump(mode="json")
        row.finished_at = current_time() if status == RunStatus.DONE else None
        self._session.add(row)
        self._session.commit()

    def save_failure(self, run_id: str, error: str) -> None:
        row = self._find_row(run_id)
        if row is None:
            return
        row.status = RunStatus.FAILED
        row.error = error
        row.finished_at = current_time()
        self._session.add(row)
        self._session.commit()

    def _find_row(self, run_id: str) -> SyncRun | None:
        return self._session.exec(
            select(SyncRun).where(SyncRun.id == run_id, SyncRun.user_id == self._user_id)
        ).first()

    @staticmethod
    def _present(row: SyncRun) -> SyncRunView:
        finished = row.finished_at
        return SyncRunView(
            id=row.id,
            status=RunStatus(row.status),
            report=SyncReport.model_validate(row.report),
            error=row.error,
            created_at=row.created_at.replace(tzinfo=UTC),
            finished_at=None if finished is None else finished.replace(tzinfo=UTC),
        )


def list_users_with_mail(session: Session) -> list[int]:
    rows = session.exec(select(MailConnection.user_id).distinct())
    return sorted(rows)


def list_users_with_profile(session: Session) -> list[int]:
    return sorted(session.exec(select(Profile.user_id).distinct()))


def mark_stale_runs_failed(session: Session, moment: datetime) -> None:
    for row in session.exec(select(SyncRun).where(SyncRun.status.in_(ACTIVE_STATUSES))):
        row.status = RunStatus.FAILED
        row.error = "The server restarted while this run was in progress."
        row.finished_at = moment
        session.add(row)
    session.commit()
