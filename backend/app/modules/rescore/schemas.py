from datetime import datetime

from sqlmodel import SQLModel


class ScoreMove(SQLModel):
    job_id: int
    title: str
    company: str
    before: int
    after: int

    @property
    def change(self) -> int:
        return self.after - self.before


class RescoreRunRecord(SQLModel):
    id: int
    total: int
    failed: int
    moves: list[ScoreMove]
    started_at: datetime
    finished_at: datetime | None
    reported_at: datetime | None


class RankedJob(SQLModel):
    score: int
    title: str
    company: str


class RescoreSummary(SQLModel):
    """What a finished re-score changed, for the daily report."""

    run_id: int
    rescored: int
    failed: int
    risers: list[ScoreMove]
    fallers: list[ScoreMove]
    top_jobs: list[RankedJob]
