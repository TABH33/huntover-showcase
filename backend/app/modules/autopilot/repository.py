from datetime import datetime
from typing import Protocol

from sqlmodel import Session, select

from app.db.models import AutopilotPause
from app.modules.autopilot.schemas import AutopilotStatus


class AutopilotStore(Protocol):
    def read(self) -> AutopilotStatus: ...

    def save_paused(self, paused_at: datetime) -> None: ...

    def clear(self) -> None: ...


class SqlAutopilotStore:
    """A row exists only while the user's autopilot is paused."""

    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def read(self) -> AutopilotStatus:
        row = self._session.get(AutopilotPause, self._user_id)
        if row is None:
            return AutopilotStatus()
        return AutopilotStatus(paused=True, paused_at=row.paused_at)

    def save_paused(self, paused_at: datetime) -> None:
        self._session.merge(AutopilotPause(user_id=self._user_id, paused_at=paused_at))
        self._session.commit()

    def clear(self) -> None:
        row = self._session.get(AutopilotPause, self._user_id)
        if row is not None:
            self._session.delete(row)
            self._session.commit()


def list_running_users(session: Session, user_ids: list[int]) -> list[int]:
    paused = set(session.exec(select(AutopilotPause.user_id)))
    return [user_id for user_id in user_ids if user_id not in paused]
