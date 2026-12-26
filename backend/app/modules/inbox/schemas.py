from datetime import datetime

from sqlmodel import SQLModel


class NewJob(SQLModel):
    title: str
    company: str
    url: str = ""
    source: str = ""
    description: str = ""
    location: str = ""
    salary: str = ""
    posted_at: datetime | None = None


class AppliedNote(SQLModel):
    application_id: int = 0
    summary: str
    same_role: bool


class JobFacts(SQLModel):
    """The few columns that counting and charting need, without descriptions or reasons."""

    created_at: datetime | None
    source: str
    company: str
    thin_ad: bool
    fit_score: int | None
    excluded: bool


class JobRecord(SQLModel):
    id: int
    title: str
    company: str
    url: str
    source: str
    description: str
    fit_score: int | None
    model_score: int | None = None
    location: str = ""
    salary: str = ""
    posted_at: datetime | None = None
    fit_reasons: list[str] = []
    missing_skills: list[str] = []
    excluded: bool = False
    excluded_reason: str = ""
    thin_ad: bool = False
    pinned: bool = False
    created_at: datetime | None = None
    careers_url: str = ""
    ats_kind: str = ""
    apply_email: str = ""
    apply_email_source: str = ""
    apply_email_context: str = ""
    apply_email_speculative: bool = False
    portal_only: bool = False
    resolver_status: str = ""
    resolver_checked_at: datetime | None = None
    application: AppliedNote | None = None

    def as_text(self) -> str:
        lines = [f"Title: {self.title}", f"Company: {self.company}"]
        if self.location:
            lines.append(f"Location: {self.location}")
        if self.salary:
            lines.append(f"Salary: {self.salary}")
        lines.append(f"Description: {self.description}")
        return "\n".join(lines)


class JobResolution(SQLModel):
    status: str
    careers_url: str = ""
    ats_kind: str = ""
    apply_email: str = ""
    apply_email_source: str = ""
    apply_email_context: str = ""
    apply_email_speculative: bool = False
    portal_only: bool = False


class PastedAd(SQLModel):
    description: str


class JobTidy(SQLModel):
    location: str
    dedupe_key: str


class CleanReport(SQLModel):
    normalised: int = 0
    duplicates: int = 0
    training_programs: int = 0


class FitDetails(SQLModel):
    score: int
    reasons: list[str]
    missing_skills: list[str]
    model_score: int | None = None
