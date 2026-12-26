from datetime import date, datetime

from sqlmodel import SQLModel

from app.db.models import ApplicationStatus, ChangeSource


class NewApplication(SQLModel):
    job_id: int | None = None
    title: str
    company: str
    url: str = ""
    source: str = ""
    status: ApplicationStatus = ApplicationStatus.NEEDS_ACTION
    next_step: str = ""
    contact_email: str = ""
    follow_up_on: date | None = None
    applied_at: datetime | None = None
    imported: bool = False
    note: str = ""


class StatusChange(SQLModel):
    status: ApplicationStatus
    note: str = ""


class StatusUpdate(SQLModel):
    status: ApplicationStatus
    source: ChangeSource
    note: str = ""


class ApplicationEdit(SQLModel):
    title: str | None = None
    company: str | None = None
    next_step: str | None = None
    contact_email: str | None = None
    follow_up_on: date | None = None
    applied_at: datetime | None = None
    employer_activity_at: datetime | None = None
    last_exchange_at: datetime | None = None
    activity_sender: str | None = None
    activity_excerpt: str | None = None
    due_on: date | None = None
    action_url: str | None = None


class TrackedApplication(SQLModel):
    id: int
    job_id: int = 0
    title: str
    company: str
    url: str
    source: str
    status: ApplicationStatus
    next_step: str
    contact_email: str
    follow_up_on: date | None
    applied_at: datetime | None
    employer_activity_at: datetime | None = None
    last_exchange_at: datetime | None = None
    activity_sender: str = ""
    activity_excerpt: str = ""
    due_on: date | None = None
    action_url: str = ""
    imported: bool = False


class StatusEvent(SQLModel):
    from_status: str
    to_status: str
    source: ChangeSource
    note: str
    created_at: datetime


class ReplyEvent(SQLModel):
    application_id: int
    title: str
    company: str
    status: str
    note: str
    received_at: datetime
    due_on: date | None = None
