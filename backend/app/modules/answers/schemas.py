from datetime import datetime
from enum import StrEnum

from pydantic import computed_field
from sqlmodel import SQLModel

from app.core.answer_topics import AnswerTopic


class NewAnswer(SQLModel):
    question: str
    answer: str


class NewBankAnswer(SQLModel):
    topic: AnswerTopic
    question: str
    question_key: str
    answer: str


class BankAnswer(SQLModel):
    id: int
    topic: AnswerTopic
    question: str
    answer: str
    updated_at: datetime
    last_used_at: datetime | None = None


class ProfileAnswerKind(StrEnum):
    CHOICE = "choice"
    TEXT = "text"


class ProfileAnswer(SQLModel):
    field: str
    question: str
    answer: str
    kind: ProfileAnswerKind


class AnswerChange(SQLModel):
    answer: str


class AnswerSource(StrEnum):
    PROFILE = "profile"
    BANK = "bank"
    ADAPTED = "adapted"
    NONE = "none"


class AnswerSuggestion(SQLModel):
    question: str
    topic: AnswerTopic
    answer: str
    source: AnswerSource
    reason: str = ""

    @computed_field
    @property
    def needs_review(self) -> bool:
        return self.source in (AnswerSource.ADAPTED, AnswerSource.NONE)


class AnswerBook(SQLModel):
    from_profile: list[ProfileAnswer]
    saved: list[BankAnswer]
    unanswered: list[str]
