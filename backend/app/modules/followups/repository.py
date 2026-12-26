from typing import Protocol

from sqlmodel import Session, select

from app.db.models import FollowUpDraft, FollowUpStatus
from app.modules.followups.schemas import NewFollowUp, StoredFollowUp


class FollowUpRepository(Protocol):
    def add(self, new: NewFollowUp) -> StoredFollowUp: ...

    def find(self, follow_up_id: int) -> StoredFollowUp | None: ...

    def list_with_status(self, status: FollowUpStatus) -> list[StoredFollowUp]: ...

    def application_ids(self) -> frozenset[int]: ...

    def update_text(self, follow_up_id: int, text: str) -> None: ...

    def update_status(self, follow_up_id: int, status: FollowUpStatus) -> None: ...


class SqlFollowUpRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def add(self, new: NewFollowUp) -> StoredFollowUp:
        row = FollowUpDraft(user_id=self._user_id, **new.model_dump())
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def find(self, follow_up_id: int) -> StoredFollowUp | None:
        row = self._find_owned(follow_up_id)
        return None if row is None else self._present(row)

    def list_with_status(self, status: FollowUpStatus) -> list[StoredFollowUp]:
        rows = self._session.exec(
            self._select_owned().where(FollowUpDraft.status == status).order_by(FollowUpDraft.id)
        )
        return [self._present(row) for row in rows]

    def application_ids(self) -> frozenset[int]:
        rows = self._session.exec(self._select_owned())
        return frozenset(row.application_id for row in rows)

    def update_text(self, follow_up_id: int, text: str) -> None:
        self._update(follow_up_id, text=text)

    def update_status(self, follow_up_id: int, status: FollowUpStatus) -> None:
        self._update(follow_up_id, status=status)

    def _update(self, follow_up_id: int, **changes) -> None:
        row = self._find_owned(follow_up_id)
        if row is None:
            return
        row.sqlmodel_update(changes)
        self._session.add(row)
        self._session.commit()

    def _find_owned(self, follow_up_id: int) -> FollowUpDraft | None:
        query = self._select_owned().where(FollowUpDraft.id == follow_up_id)
        return self._session.exec(query).first()

    def _select_owned(self):
        return select(FollowUpDraft).where(FollowUpDraft.user_id == self._user_id)

    @staticmethod
    def _present(row: FollowUpDraft) -> StoredFollowUp:
        return StoredFollowUp.model_validate(row, from_attributes=True)
