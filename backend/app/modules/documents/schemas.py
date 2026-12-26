from datetime import datetime

from pydantic import computed_field
from sqlmodel import Field, SQLModel


class NewLetter(SQLModel):
    provider: str
    text: str
    word_count: int
    flags: list[str] = Field(default_factory=list)
    title_based: bool = False


class LetterRecord(SQLModel):
    id: int
    job_id: int
    version: int
    provider: str
    text: str
    word_count: int
    file_name: str
    flags: list[str]
    title_based: bool = False
    text_deleted_at: datetime | None
    created_at: datetime

    @computed_field
    @property
    def needs_review(self) -> bool:
        return bool(self.flags)

    @computed_field
    @property
    def auto_send_allowed(self) -> bool:
        return not self.flags


class CleanupReport(SQLModel):
    files_removed: int = 0
    letters_cleared: int = 0


class TitleLetterReport(SQLModel):
    written: int = 0
    problems: list[str] = []


class LetterRunRecord(SQLModel):
    started_at: datetime
    batch_size: int
    calls: int
    tokens: int
    letters: int

    @computed_field
    @property
    def tokens_per_letter(self) -> int:
        return round(self.tokens / self.letters) if self.letters else 0


class PremiumTotals(SQLModel):
    calls: int
    tokens: int
