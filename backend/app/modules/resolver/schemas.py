from sqlmodel import SQLModel

FULL_AD = "full_ad"
PORTAL_ONLY = "portal_only"
APPLY_EMAIL = "apply_email"
CAREERS_ONLY = "careers_only"
NO_SITE = "no_site"


class ResolverLine(SQLModel):
    job_id: int
    title: str
    company: str
    status: str
    apply_email: str = ""
    ats_kind: str = ""


class ResolverReport(SQLModel):
    checked: int = 0
    full_ads: int = 0
    emails: int = 0
    portal_only: int = 0
    nothing_found: int = 0
    lines: list[ResolverLine] = []
    full_ad_job_ids: list[int] = []


class ResolverRules(SQLModel):
    jobs_per_run: int = 40
    jobs_per_day: int = 80
    recheck_days: int = 7


class ResolverSummary(SQLModel):
    checked: int = 0
    full_ads: int = 0
    emails: int = 0
    portal_only: int = 0
    waiting: int = 0
