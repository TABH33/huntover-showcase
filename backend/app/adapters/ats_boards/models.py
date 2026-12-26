from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

DESCRIPTION_LIMIT = 6000


class BoardJob(BaseModel):
    title: str
    url: str
    location: str = ""
    country: str = ""
    remote: bool = False
    description: str = ""
    salary: str = ""
    posted_at: datetime | None = None


class AtsBoardReader(Protocol):
    name: str

    def fetch(self, slug: str) -> list[BoardJob]:
        """Every public posting of the board; empty when the company has no such board."""
        ...
