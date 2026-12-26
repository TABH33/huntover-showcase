from datetime import datetime

from sqlmodel import SQLModel


class NewWatchedCompany(SQLModel):
    name: str


class WatchedCompanyRecord(SQLModel):
    id: int
    name: str
    ats: str
    slug: str
    last_fetched_at: datetime | None
    last_job_count: int
    retry_after: datetime | None = None


class BoardMatch(SQLModel):
    ats: str
    slug: str


class FetchReport(SQLModel):
    companies: int = 0
    postings: int = 0
    australian: int = 0
    added: int = 0
    skipped_training_programs: int = 0
    expired: int = 0
    deferred: list[str] = []
    problems: list[str] = []


class DiscoveryReport(SQLModel):
    pending: int = 0
    found: list[str] = []
    not_found: list[str] = []
    deferred: list[str] = []
    problems: list[str] = []


class SeedReport(SQLModel):
    watching: list[str] = []
    dropped: list[str] = []
