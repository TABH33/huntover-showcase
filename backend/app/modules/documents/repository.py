from datetime import datetime
from typing import Protocol

from sqlmodel import Session, select

from app.db.models import CoverLetterRecord
from app.modules.documents.schemas import LetterRecord, NewLetter


class LetterRepository(Protocol):
    def add(self, job_id: int, new: NewLetter) -> LetterRecord: ...

    def list_for_job(self, job_id: int) -> list[LetterRecord]: ...

    def list_with_files(self) -> list[LetterRecord]: ...

    def set_file_name(self, letter_id: int, file_name: str) -> None: ...

    def clear_text(self, job_id: int, moment: datetime) -> int: ...


class SqlLetterRepository:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def add(self, job_id: int, new: NewLetter) -> LetterRecord:
        latest = max((letter.version for letter in self.list_for_job(job_id)), default=0)
        row = CoverLetterRecord(
            user_id=self._user_id, job_id=job_id, version=latest + 1, **new.model_dump()
        )
        self._session.add(row)
        self._session.commit()
        return self._present(row)

    def list_for_job(self, job_id: int) -> list[LetterRecord]:
        rows = self._session.exec(
            self._select_owned()
            .where(CoverLetterRecord.job_id == job_id)
            .order_by(CoverLetterRecord.version)
        )
        return [self._present(row) for row in rows]

    def list_with_files(self) -> list[LetterRecord]:
        rows = self._session.exec(self._select_owned().where(CoverLetterRecord.file_name != ""))
        return [self._present(row) for row in rows]

    def set_file_name(self, letter_id: int, file_name: str) -> None:
        row = self._session.get(CoverLetterRecord, letter_id)
        if row is None or row.user_id != self._user_id:
            return
        row.file_name = file_name
        self._session.add(row)
        self._session.commit()

    def clear_text(self, job_id: int, moment: datetime) -> int:
        rows = self._session.exec(
            self._select_owned().where(
                CoverLetterRecord.job_id == job_id, CoverLetterRecord.text_deleted_at.is_(None)
            )
        ).all()
        for row in rows:
            row.text = ""
            row.text_deleted_at = moment
            self._session.add(row)
        self._session.commit()
        return len(rows)

    def _select_owned(self):
        return select(CoverLetterRecord).where(CoverLetterRecord.user_id == self._user_id)

    @staticmethod
    def _present(row: CoverLetterRecord) -> LetterRecord:
        return LetterRecord.model_validate(row, from_attributes=True)
