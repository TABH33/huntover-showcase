from datetime import UTC, date, datetime
from enum import StrEnum

from sqlalchemy import JSON
from sqlmodel import Field, SQLModel


def current_time() -> datetime:
    return datetime.now(UTC)


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=current_time)


class ApplicationStatus(StrEnum):
    APPLIED = "applied"
    WAITING = "waiting"
    ASSESSMENT = "assessment"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    CLOSED = "closed"
    NEEDS_ACTION = "needs_action"
    WITHDRAWN = "withdrawn"


class FollowUpStatus(StrEnum):
    DRAFT = "draft"
    SENT = "sent"
    DISMISSED = "dismissed"


class ChangeSource(StrEnum):
    MANUAL = "manual"
    EMAIL = "email"


class ProfileData(SQLModel):
    full_name: str
    email: str
    phone: str = ""
    location: str = ""
    summary: str = ""
    skills: list[str] = Field(default_factory=list, sa_type=JSON)
    target_roles: list[str] = Field(default_factory=list, sa_type=JSON)
    target_locations: list[str] = Field(default_factory=list, sa_type=JSON)
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    work_rights: str = ""
    has_full_work_rights: bool = False
    is_citizen_or_resident: bool = False
    sponsorship_answer: str = ""
    background: str = ""
    cv_file: str = ""
    previous_cv_file: str = ""


class Profile(ProfileData, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)


class Job(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    title: str
    company: str
    url: str = ""
    source: str = ""
    description: str = ""
    location: str = ""
    salary: str = ""
    posted_at: datetime | None = None
    dedupe_key: str = Field(default="", index=True)
    fit_score: int | None = None
    model_score: int | None = None
    fit_reasons: list[str] = Field(default_factory=list, sa_type=JSON)
    missing_skills: list[str] = Field(default_factory=list, sa_type=JSON)
    excluded: bool = False
    excluded_reason: str = ""
    thin_ad: bool = False
    pinned: bool = False
    careers_url: str = ""
    ats_kind: str = ""
    apply_email: str = ""
    apply_email_source: str = ""
    apply_email_context: str = ""
    apply_email_speculative: bool = False
    portal_only: bool = False
    resolver_status: str = ""
    resolver_checked_at: datetime | None = None
    created_at: datetime = Field(default_factory=current_time)


class Application(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    status: ApplicationStatus = ApplicationStatus.NEEDS_ACTION
    next_step: str = ""
    contact_email: str = ""
    follow_up_on: date | None = None
    applied_at: datetime | None = None
    employer_activity_at: datetime | None = None
    last_exchange_at: datetime | None = None
    activity_sender: str = ""
    activity_excerpt: str = ""
    due_on: date | None = None
    action_url: str = ""
    imported: bool = False
    created_at: datetime = Field(default_factory=current_time)


class AnswerBankEntry(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    topic: str
    question: str
    question_key: str = Field(index=True)
    answer: str
    updated_at: datetime = Field(default_factory=current_time)
    last_used_at: datetime | None = None


class FollowUpDraft(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    application_id: int = Field(foreign_key="application.id", index=True)
    subject: str
    text: str
    provider: str
    flags: list[str] = Field(default_factory=list, sa_type=JSON)
    status: FollowUpStatus = FollowUpStatus.DRAFT
    created_at: datetime = Field(default_factory=current_time)


class WatchedCompany(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    name: str
    ats: str
    slug: str
    last_fetched_at: datetime | None = None
    last_job_count: int = 0
    retry_after: datetime | None = None
    created_at: datetime = Field(default_factory=current_time)


class CompanyResearchRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    company_key: str = Field(index=True)
    domain: str
    payload: str
    fetched_at: datetime = Field(default_factory=current_time)


class CoverLetterRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    version: int
    provider: str
    text: str = ""
    word_count: int = 0
    file_name: str = ""
    flags: list[str] = Field(default_factory=list, sa_type=JSON)
    title_based: bool = False
    text_deleted_at: datetime | None = None
    created_at: datetime = Field(default_factory=current_time)


class UsageRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    provider: str
    task: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0
    cost_aud: float
    created_at: datetime = Field(default_factory=current_time, index=True)


class LetterRun(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    started_at: datetime = Field(default_factory=current_time)
    batch_size: int
    calls: int
    tokens: int
    letters: int


class ScheduledRun(SQLModel, table=True):
    job_id: str = Field(primary_key=True)
    started_at: datetime = Field(default_factory=current_time)


class RescoreRun(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    total: int = 0
    failed: int = 0
    moves: list[dict] = Field(default_factory=list, sa_type=JSON)
    started_at: datetime = Field(default_factory=current_time)
    finished_at: datetime | None = None
    reported_at: datetime | None = None


class AutopilotPause(SQLModel, table=True):
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    paused_at: datetime = Field(default_factory=current_time)


class PremiumPause(SQLModel, table=True):
    user_id: int = Field(foreign_key="user.id", primary_key=True)
    resume_at: datetime


class QueuedPremiumTask(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    task: str
    subject: str = ""
    retry_after: datetime
    queued_at: datetime = Field(default_factory=current_time)


class ApplicationEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    application_id: int = Field(foreign_key="application.id", index=True)
    from_status: str = ""
    to_status: str
    source: ChangeSource
    note: str = ""
    created_at: datetime = Field(default_factory=current_time)


class MailConnection(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    provider: str
    encrypted_token: str
    connected_at: datetime = Field(default_factory=current_time)
    last_synced_at: datetime | None = None


class MailAuthorization(SQLModel, table=True):
    state: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="user.id")
    provider: str
    data: dict = Field(default_factory=dict, sa_type=JSON)
    created_at: datetime = Field(default_factory=current_time)


class ProcessedMessage(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    provider: str
    message_id: str = Field(index=True)


class ReviewEmail(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    provider: str
    message_id: str
    sender: str
    subject: str
    excerpt: str
    category: str
    company_hint: str = ""
    role_hint: str = ""
    job_url: str = ""
    received_at: datetime
    created_at: datetime = Field(default_factory=current_time)


class SyncRun(SQLModel, table=True):
    id: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    status: str
    report: dict = Field(default_factory=dict, sa_type=JSON)
    error: str = ""
    created_at: datetime = Field(default_factory=current_time)
    finished_at: datetime | None = None


class OutboundEmail(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    job_id: int | None = Field(default=None, index=True)
    company_key: str = Field(default="", index=True)
    company: str = ""
    kind: str = "application"
    to_address: str
    subject: str
    body: str
    flags: list[str] = Field(default_factory=list, sa_type=JSON)
    fit_score: int | None = None
    status: str = Field(default="pending_approval", index=True)
    scheduled_for: datetime | None = None
    sent_at: datetime | None = None
    provider_message_id: str = ""
    thread_id: str = ""
    rfc_message_id: str = ""
    error: str = ""
    created_at: datetime = Field(default_factory=current_time)


class EmailAuditRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    outbound_id: int = Field(foreign_key="outboundemail.id", index=True)
    event: str
    detail: str = ""
    created_at: datetime = Field(default_factory=current_time)


class SearchCacheRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    query_key: str = Field(index=True)
    hits: str
    created_at: datetime = Field(default_factory=current_time)


class BoardAttempt(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="user.id", index=True)
    name_key: str = Field(index=True)
    found: bool = False
    checked_at: datetime = Field(default_factory=current_time)
