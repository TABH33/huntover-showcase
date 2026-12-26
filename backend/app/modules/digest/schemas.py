from datetime import datetime

from sqlmodel import Field, SQLModel

from app.modules.inbox import JobRecord
from app.modules.tracker import ReplyEvent


class UsageDigest(SQLModel):
    calls_today: int
    call_cap: int
    tokens_today: int
    token_cap: int
    month_cost_aud: float
    month_budget_aud: float
    paused_until: datetime | None
    resumes_at: datetime | None = None


class WaitingDigest(SQLModel):
    total: int
    by_kind: dict[str, int] = Field(default_factory=dict)


class DailyTarget(SQLModel):
    target: int
    applied_today: int
    min_fit_score: int
    eligible_jobs: int


class Digest(SQLModel):
    generated_at: datetime
    new_top_jobs: list[JobRecord]
    top_jobs: list[JobRecord]
    waiting: WaitingDigest
    replies: list[ReplyEvent]
    usage: UsageDigest
    daily_target: DailyTarget
