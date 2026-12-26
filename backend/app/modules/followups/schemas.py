from datetime import date, datetime

from sqlmodel import Field, SQLModel

from app.db.models import FollowUpStatus


class NewFollowUp(SQLModel):
    application_id: int
    subject: str
    text: str
    provider: str
    flags: list[str] = Field(default_factory=list)


class StoredFollowUp(NewFollowUp):
    id: int
    status: FollowUpStatus
    created_at: datetime


class FollowUp(StoredFollowUp):
    title: str
    company: str
    contact_email: str
    applied_on: date | None


class FollowUpReport(SQLModel):
    drafted: int = 0
    failed: int = 0
    problems: list[str] = Field(default_factory=list)


class FollowUpEdit(SQLModel):
    text: str
