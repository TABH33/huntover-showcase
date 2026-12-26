from datetime import datetime
from enum import StrEnum

from sqlmodel import SQLModel

from app.modules.inbox import CleanReport
from app.modules.resolver import ResolverReport
from app.modules.scoring import ScoringReport
from app.modules.watchlist import FetchReport


class PipelineState(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class PipelineReport(SQLModel):
    boards: FetchReport = FetchReport()
    cleaning: CleanReport = CleanReport()
    resolver: ResolverReport = ResolverReport()
    scoring: ScoringReport = ScoringReport()
    title_letters: int = 0
    researched: int = 0
    problems: list[str] = []


class PipelineStatus(SQLModel):
    state: PipelineState = PipelineState.IDLE
    step: str = ""
    started_at: datetime | None = None
    finished_at: datetime | None = None
    report: PipelineReport = PipelineReport()
    error: str = ""
