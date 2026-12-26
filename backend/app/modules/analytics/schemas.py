from datetime import date

from sqlmodel import SQLModel


class DayCount(SQLModel):
    day: date
    count: int
    imported: int = 0


class PipelineStats(SQLModel):
    jobs_found: int
    fit_50_plus: int
    fit_60_plus: int
    applied: int
    replied: int
    interviews: int


class TodayStats(SQLModel):
    applied_today: int
    daily_target: int
    applied_this_week: int
    applied_last_week: int
    week_change_ready: bool = False
    imported_total: int = 0
    applied_30_days: int
    replies_30_days: int
    response_rate: float | None
    per_day: list[DayCount]
    pipeline: PipelineStats
    next_run: str
    interviews_and_assessments: int = 0
    next_due_company: str = ""
    next_due_on: date | None = None


class CumulativePoint(SQLModel):
    day: date
    applied: int
    target: int


class ChannelStats(SQLModel):
    channel: str
    label: str
    applications: int
    replies: int
    response_rate: float | None


class FitBucket(SQLModel):
    label: str
    count: int
    worth_applying: bool


class SourceShare(SQLModel):
    label: str
    count: int
    share: float
    companies: int
    title_only: int


class AnalyticsOverview(SQLModel):
    range: str
    start: date
    end: date
    applications: int
    per_day: list[DayCount]
    replies: int
    response_rate: float | None
    median_days_to_reply: float | None
    hours_saved: float
    cumulative: list[CumulativePoint]
    channels: list[ChannelStats]
    fit_histogram: list[FitBucket]
    sources: list[SourceShare]
    insight: str
