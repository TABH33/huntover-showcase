from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from sqlmodel import Session, select

from app.adapters.ats_boards import AtsBoardReader
from app.adapters.web_search import WebSearch
from app.core.ats_links import find_ats_references
from app.core.errors import AtsBoardError, WebSearchError
from app.core.job_text import company_key, squash
from app.db.models import BoardAttempt, current_time
from app.modules.watchlist.detection import detect_board
from app.modules.watchlist.repository import WatchlistRepository
from app.modules.watchlist.schemas import BoardMatch, DiscoveryReport

RECHECK_DAYS = 30
SLUG_NAME_PREFIX = 6


class DiscoveryLog(Protocol):
    def was_checked_since(self, name_key: str, since: datetime) -> bool: ...

    def record(self, name_key: str, found: bool, moment: datetime) -> None: ...


class SqlDiscoveryLog:
    def __init__(self, session: Session, user_id: int) -> None:
        self._session = session
        self._user_id = user_id

    def was_checked_since(self, name_key: str, since: datetime) -> bool:
        row = self._session.exec(
            select(BoardAttempt.id).where(
                BoardAttempt.user_id == self._user_id,
                BoardAttempt.name_key == name_key,
                BoardAttempt.checked_at >= since,
            )
        ).first()
        return row is not None

    def record(self, name_key: str, found: bool, moment: datetime) -> None:
        self._session.add(
            BoardAttempt(user_id=self._user_id, name_key=name_key, found=found, checked_at=moment)
        )
        self._session.commit()


@dataclass(frozen=True)
class DiscoveryParts:
    repository: WatchlistRepository
    readers: list[AtsBoardReader]
    search: WebSearch
    log: DiscoveryLog


class BoardDiscovery:
    """Finds each employer's public job board: guessed slugs first, then one cached search."""

    def __init__(self, parts: DiscoveryParts) -> None:
        self._parts = parts
        self._readers = {reader.name: reader for reader in parts.readers}
        self._search_open = True

    def discover(self, names: list[str], limit: int) -> DiscoveryReport:
        report = DiscoveryReport()
        moment = current_time()
        since = moment - timedelta(days=RECHECK_DAYS)
        pending = [name for name in dict.fromkeys(names) if self._is_pending(name, since)]
        report.pending = len(pending)
        for name in pending[:limit]:
            self._check(name, moment, report)
        return report

    def _is_pending(self, name: str, since: datetime) -> bool:
        if self._parts.repository.find_by_name(name) is not None:
            return False
        return not self._parts.log.was_checked_since(company_key(name), since)

    def _check(self, name: str, moment: datetime, report: DiscoveryReport) -> None:
        board = detect_board(self._parts.readers, name, report.problems)
        searched = board is None and self._search_open
        if searched:
            board = self._find_by_search(name)
        if board is not None:
            self._parts.repository.add(name, board)
            self._parts.log.record(company_key(name), True, moment)
            report.found.append(f"{name} ({board.ats}:{board.slug})")
            return
        if self._search_open:
            self._parts.log.record(company_key(name), False, moment)
            report.not_found.append(name)
        else:
            report.deferred.append(name)

    def _find_by_search(self, name: str) -> BoardMatch | None:
        try:
            hits = self._parts.search.search(f"{name} careers jobs Australia")
        except WebSearchError:
            self._search_open = False
            return None
        key = company_key(name)[:SLUG_NAME_PREFIX]
        for reference in find_ats_references(hit.url for hit in hits):
            reader = self._readers.get(reference.kind)
            if (
                reader is not None
                and key in squash(reference.slug)
                and self._responds(reader, reference.slug)
            ):
                return BoardMatch(ats=reference.kind, slug=reference.slug)
        return None

    @staticmethod
    def _responds(reader: AtsBoardReader, slug: str) -> bool:
        try:
            reader.fetch(slug)
        except AtsBoardError:
            return False
        return True
