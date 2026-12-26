from datetime import UTC, datetime

from sqlmodel import Session

from app.db.models import ScheduledRun


class SqlRunLedger:
    def __init__(self, session: Session) -> None:
        self._session = session

    def last_started(self, job_id: str) -> datetime | None:
        row = self._session.get(ScheduledRun, job_id)
        return None if row is None else row.started_at.replace(tzinfo=UTC)

    def save_started(self, job_id: str, moment: datetime) -> None:
        self._session.merge(ScheduledRun(job_id=job_id, started_at=moment))
        self._session.commit()
