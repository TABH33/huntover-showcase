from typing import Protocol

from app.adapters.ats_boards import AtsBoardReader, BoardJob
from app.adapters.web_reader import WebReader
from app.core.errors import AtsBoardError
from app.core.job_text import MINIMUM_AD_CHARACTERS, is_same_role, short_title, squash
from app.core.platform_rules import is_openable
from app.modules.inbox import JobRecord
from app.modules.watchlist import slug_candidates


class FullAdSource(Protocol):
    def find_full_ad(self, job: JobRecord) -> str:
        """The complete ad text, or an empty string when none could be found."""
        ...


class JobAdFinder:
    def __init__(self, web: WebReader, boards: list[AtsBoardReader]) -> None:
        self._web = web
        self._boards = boards

    def find_full_ad(self, job: JobRecord) -> str:
        page = self._read_link(job.url)
        if len(page) >= MINIMUM_AD_CHARACTERS:
            return page
        return self._read_company_board(job) or page

    def _read_link(self, url: str) -> str:
        return self._web.read_page(url) if is_openable(url) else ""

    def _read_company_board(self, job: JobRecord) -> str:
        wanted = squash(short_title(job.title))
        for slug in slug_candidates(job.company):
            for reader in self._boards:
                posting = find_posting(self._fetch_board(reader, slug), wanted)
                if posting is not None:
                    return posting.description
        return ""

    @staticmethod
    def _fetch_board(reader: AtsBoardReader, slug: str) -> list[BoardJob]:
        try:
            return reader.fetch(slug)
        except AtsBoardError:
            return []


def find_posting(postings: list[BoardJob], wanted: str) -> BoardJob | None:
    return next(
        (posting for posting in postings if is_same_role(wanted, posting_title=posting.title)), None
    )
