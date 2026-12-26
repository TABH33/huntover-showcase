from datetime import datetime
from enum import StrEnum

from sqlmodel import SQLModel


class TaskState(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class BackgroundTask(SQLModel):
    id: str
    kind: str
    label: str
    state: TaskState = TaskState.RUNNING
    step: str = ""
    error: str = ""
    started_at: datetime
    finished_at: datetime | None = None
