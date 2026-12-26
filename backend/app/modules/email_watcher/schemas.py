from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlmodel import SQLModel

from app.adapters.email_classification import EmailClassification


class ProcessOutcome(StrEnum):
    UPDATED = "updated"
    REVIEW = "review"
    IGNORED = "ignored"
    DISCOVERED = "discovered"


class ProviderStatus(SQLModel):
    provider: str
    configured: bool
    connected: bool
    missing: list[str]
    last_synced_at: datetime | None


class AuthorizationLink(SQLModel):
    provider: str
    authorization_url: str


class SyncItem(SQLModel):
    provider: str
    sender: str
    subject: str
    received_at: datetime
    category: str
    company: str
    role: str
    outcome: ProcessOutcome
    application_id: int | None = None


@dataclass(frozen=True)
class TriageResult:
    outcome: ProcessOutcome
    classification: EmailClassification
    application_id: int | None = None
    jobs_found: int = 0


class SyncReport(SQLModel):
    fetched: int = 0
    job_related: int = 0
    updated: int = 0
    sent_to_review: int = 0
    ignored: int = 0
    jobs_discovered: int = 0
    replies_found: int = 0
    bounces_found: int = 0
    failed: int = 0
    problems: list[str] = []
    items: list[SyncItem] = []


class ReviewItem(SQLModel):
    id: int
    provider: str
    sender: str
    subject: str
    excerpt: str
    category: str
    company_hint: str
    role_hint: str = ""
    job_url: str = ""
    received_at: datetime


@dataclass(frozen=True)
class StoredConnection:
    encrypted_token: str
    last_synced_at: datetime | None


@dataclass(frozen=True)
class PendingAuthorization:
    provider: str
    data: dict
