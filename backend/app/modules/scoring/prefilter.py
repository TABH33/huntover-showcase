import re

from sqlmodel import SQLModel

from app.core.role_keywords import (
    DEFAULT_HOME_PLACES,
    DEFAULT_OTHER_PLACES,
    DEFAULT_REJECT_KEYWORDS,
    DEFAULT_TITLE_KEYWORDS,
)
from app.modules.inbox import JobRecord

UNRELATED_ROLE = "unrelated_role"
WRONG_LOCATION = "wrong_location"
KEEP = ""


class RolePrefilter(SQLModel):
    """Deterministic and free: decides which jobs deserve a model call at all."""

    title_keywords: list[str] = DEFAULT_TITLE_KEYWORDS
    reject_keywords: list[str] = DEFAULT_REJECT_KEYWORDS
    home_places: list[str] = DEFAULT_HOME_PLACES
    other_places: list[str] = DEFAULT_OTHER_PLACES

    def drop_reason(self, job: JobRecord) -> str:
        title = _spaced(job.title)
        if _mentions(title, self.reject_keywords) or not _mentions(title, self.title_keywords):
            return UNRELATED_ROLE
        if self._is_elsewhere(_spaced(job.location)):
            return WRONG_LOCATION
        return KEEP

    def _is_elsewhere(self, location: str) -> bool:
        if _mentions(location, self.home_places):
            return False
        return _mentions(location, self.other_places)


def _spaced(text: str) -> str:
    return re.sub(r"[-_/|,]+", " ", text.lower())


def _mentions(text: str, words: list[str]) -> bool:
    if not words:
        return False
    pattern = "|".join(re.escape(_spaced(word)) for word in words)
    return re.search(rf"\b(?:{pattern})\b", text) is not None
