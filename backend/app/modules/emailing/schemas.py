from datetime import datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel


class OutboundStatus(StrEnum):
    PENDING_APPROVAL = "pending_approval"
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"
    BOUNCED = "bounced"
    CANCELLED = "cancelled"


class EmailKind(StrEnum):
    APPLICATION = "application"
    SPECULATIVE = "speculative"
    FOLLOW_UP = "follow_up"


class NewOutbound(SQLModel):
    job_id: int | None = None
    company_key: str
    company: str
    kind: EmailKind = EmailKind.APPLICATION
    to_address: str
    subject: str
    body: str
    flags: list[str] = []
    fit_score: int | None = None
    status: OutboundStatus
    scheduled_for: datetime | None = None


class OutboundRecord(SQLModel):
    id: int
    job_id: int | None
    company_key: str
    company: str
    kind: EmailKind
    to_address: str
    subject: str
    body: str
    flags: list[str]
    fit_score: int | None
    status: OutboundStatus
    scheduled_for: datetime | None
    sent_at: datetime | None
    provider_message_id: str
    thread_id: str = ""
    rfc_message_id: str = ""
    error: str
    created_at: datetime
    attachments: list[str] = Field(default_factory=list)


class AuditEntry(SQLModel):
    outbound_id: int
    event: str
    detail: str
    created_at: datetime


class EmailEdit(SQLModel):
    body: str


class PrepareOutcome(SQLModel):
    job_id: int
    skipped_because: str = ""
    outbound_id: int | None = None


class PrepareReport(SQLModel):
    prepared: int = 0
    pending_approval: int = 0
    queued: int = 0
    skipped: list[PrepareOutcome] = []


class OutboxSummary(SQLModel):
    enabled: bool
    can_send: bool
    pending_approval: int
    queued: int
    sent: int
    bounced: int
    sent_today: int
    daily_cap: int
    preview: bool
