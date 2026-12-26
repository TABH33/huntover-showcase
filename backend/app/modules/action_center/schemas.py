from datetime import date
from enum import StrEnum

from sqlmodel import Field, SQLModel

from app.modules.documents import LetterRecord
from app.modules.inbox import FitDetails, JobRecord


class ActionKind(StrEnum):
    EMPLOYER_ACTIVITY = "employer_activity"
    ASSESSMENT = "assessment"
    UPCOMING = "upcoming"
    NEEDS_ACTION = "needs_action"
    READY_TO_APPLY = "ready_to_apply"
    FOLLOW_UP = "follow_up"
    QUICK_APPLY = "quick_apply"
    REVIEW = "review"


class CopyBlock(SQLModel):
    label: str
    text: str


class ActionDownload(SQLModel):
    label: str
    url: str


class ActionItem(SQLModel):
    key: str
    kind: ActionKind
    title: str
    company: str
    reason: str
    url: str = ""
    job_id: int | None = None
    application_id: int | None = None
    follow_up_id: int | None = None
    review_id: int | None = None
    score: int | None = None
    due_on: date | None = None
    letter_ready: bool = False
    pinned: bool = False
    assist_url: str = ""
    blocks: list[CopyBlock] = Field(default_factory=list)
    downloads: list[ActionDownload] = Field(default_factory=list)


class PasteAdResult(SQLModel):
    job: JobRecord
    fit: FitDetails
    qualifies: bool
    letter: LetterRecord | None = None
    problem: str = ""
