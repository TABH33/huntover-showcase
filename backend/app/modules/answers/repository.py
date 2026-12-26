from typing import Protocol

from sqlmodel import Session, select

from app.db.models import AnswerBankEntry, current_time
from app.modules.answers.schemas import BankAnswer, NewBankAnswer


class AnswerRepository(Protocol):
    def list_all(self) -> list[BankAnswer]: ...

    def find(self, answer_id: int) -> BankAnswer | None: ...

    def find_by_key(self, question_key: str) -> BankAnswer | None: ...

    def list_for_topic(self, topic: str) -> list[BankAnswer]: ...

    def save(self, new: NewBankAnswer) -> BankAnswer: ...

    def update(self, answer_id: int, answer: str) -> BankAnswer: ...

    def mark_used(self, answer_id: int) -> None: ...

    def remove(self, answer_id: int) -> None: ...


class SqlAnswerRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def list_all(self) -> list[BankAnswer]:
        rows = self._session.exec(self._select_owned().order_by(AnswerBankEntry.topic))
        return [self._present(row) for row in rows]

    def find(self, answer_id: int) -> BankAnswer | None:
        row = self._session.exec(self._select_owned().where(AnswerBankEntry.id == answer_id))
        found = row.first()
        return None if found is None else self._present(found)

    def find_by_key(self, question_key: str) -> BankAnswer | None:
        rows = self._session.exec(
            self._select_owned().where(AnswerBankEntry.question_key == question_key)
        )
        found = rows.first()
        return None if found is None else self._present(found)

    def list_for_topic(self, topic: str) -> list[BankAnswer]:
        rows = self._session.exec(
            self._select_owned()
            .where(AnswerBankEntry.topic == topic)
            .order_by(AnswerBankEntry.updated_at.desc())
        )
        return [self._present(row) for row in rows]

    def save(self, new: NewBankAnswer) -> BankAnswer:
        existing = self._session.exec(
            self._select_owned().where(AnswerBankEntry.question_key == new.question_key)
        ).first()
        row = existing or AnswerBankEntry(user_id=self._user_id, **new.model_dump())
        row.sqlmodel_update({**new.model_dump(), "updated_at": current_time()})
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def update(self, answer_id: int, answer: str) -> BankAnswer:
        row = self._owned_row(answer_id)
        row.answer = answer
        row.updated_at = current_time()
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def mark_used(self, answer_id: int) -> None:
        row = self._owned_row(answer_id)
        row.last_used_at = current_time()
        self._session.add(row)
        self._session.commit()

    def _owned_row(self, answer_id: int) -> AnswerBankEntry:
        return self._session.exec(self._select_owned().where(AnswerBankEntry.id == answer_id)).one()

    def remove(self, answer_id: int) -> None:
        row = self._session.exec(
            self._select_owned().where(AnswerBankEntry.id == answer_id)
        ).first()
        if row is None:
            return
        self._session.delete(row)
        self._session.commit()

    def _select_owned(self):
        return select(AnswerBankEntry).where(AnswerBankEntry.user_id == self._user_id)

    @staticmethod
    def _present(row: AnswerBankEntry) -> BankAnswer:
        return BankAnswer.model_validate(row, from_attributes=True)
