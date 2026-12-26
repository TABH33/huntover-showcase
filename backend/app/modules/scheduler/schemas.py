from datetime import datetime
from enum import StrEnum

from sqlmodel import SQLModel

from app.modules.email_watcher import SyncReport


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class SyncRunView(SQLModel):
    id: str
    status: RunStatus
    report: SyncReport
    error: str
    created_at: datetime
    finished_at: datetime | None
