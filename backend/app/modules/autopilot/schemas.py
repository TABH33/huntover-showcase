from datetime import datetime

from sqlmodel import SQLModel


class AutopilotStatus(SQLModel):
    paused: bool = False
    paused_at: datetime | None = None
