from datetime import UTC, datetime, timedelta

from app.adapters.ats_boards import AtsBoardReader, BoardJob
from app.core.errors import (
    AtsBoardError,
    AtsNotDetectedError,
    AtsRateLimitedError,
    DuplicateJobError,
    WatchedCompanyNotFoundError,
)
from app.core.training_programs import is_training_program
from app.db.models import current_time
from app.modules.inbox import InboxService, NewJob
from app.modules.watchlist.australia import is_australian
from app.modules.watchlist.detection import detect_board
from app.modules.watchlist.repository import WatchlistRepository
from app.modules.watchlist.schemas import FetchReport, SeedReport, WatchedCompanyRecord

MINIMUM_BACKOFF = timedelta(hours=12)
MAXIMUM_BACKOFF = timedelta(days=2)


class WatchlistService:
    def __init__(
        self, repository: WatchlistRepository, readers: list[AtsBoardReader], inbox: InboxService
    ) -> None:
        self._repository = repository
        self._readers = readers
        self._inbox = inbox

    def watch(self, name: str) -> WatchedCompanyRecord:
        existing = self._repository.find_by_name(name)
        if existing is not None:
            return existing
        board = detect_board(self._readers, name, [])
        if board is None:
            raise AtsNotDetectedError(name)
        return self._repository.add(name, board)

    def seed(self, names: list[str]) -> SeedReport:
        report = SeedReport()
        for name in names:
            try:
                self.watch(name)
                report.watching.append(name)
            except AtsNotDetectedError:
                report.dropped.append(name)
        return report

    def list_companies(self) -> list[WatchedCompanyRecord]:
        return self._repository.list_all()

    def unwatch(self, company_id: int) -> None:
        if not self._repository.remove(company_id):
            raise WatchedCompanyNotFoundError(company_id)

    def fetch_all(self) -> FetchReport:
        report = FetchReport()
        for company in self._repository.list_all():
            self._fetch_one(company, report)
        return report

    def _fetch_one(self, company: WatchedCompanyRecord, report: FetchReport) -> None:
        if self._is_deferred(company):
            report.deferred.append(company.name)
            return
        reader = next(reader for reader in self._readers if reader.name == company.ats)
        try:
            postings = reader.fetch(company.slug)
        except AtsRateLimitedError as error:
            self._defer(company, error, report)
            return
        except AtsBoardError as error:
            report.problems.append(str(error))
            return
        source = f"{company.ats}:{company.slug}"
        report.companies += 1
        report.postings += len(postings)
        local = [posting for posting in postings if is_australian(posting)]
        report.australian += len(local)
        for posting in local:
            self._add(company, posting, report)
        report.expired += self._expire_missing(source, {posting.url for posting in postings})
        self._repository.record_fetch(company.id, current_time(), len(local))

    @staticmethod
    def _is_deferred(company: WatchedCompanyRecord) -> bool:
        if company.retry_after is None:
            return False
        until = company.retry_after
        return until.replace(tzinfo=until.tzinfo or UTC) > datetime.now(UTC)

    def _defer(
        self, company: WatchedCompanyRecord, error: AtsRateLimitedError, report: FetchReport
    ) -> None:
        asked = timedelta(seconds=error.retry_after_seconds)
        self._repository.defer_fetch(
            company.id, current_time() + min(max(asked, MINIMUM_BACKOFF), MAXIMUM_BACKOFF)
        )
        report.deferred.append(company.name)

    def _add(self, company: WatchedCompanyRecord, posting: BoardJob, report: FetchReport) -> None:
        if is_training_program(posting.title, company.name):
            report.skipped_training_programs += 1
            return
        job = NewJob(
            title=posting.title,
            company=company.name,
            url=posting.url,
            source=f"{company.ats}:{company.slug}",
            description=posting.description,
            location=posting.location,
            salary=posting.salary,
            posted_at=posting.posted_at,
        )
        try:
            self._inbox.add_job(job)
        except DuplicateJobError:
            return
        report.added += 1

    def _expire_missing(self, source: str, live_urls: set[str]) -> int:
        gone = [
            job.url
            for job in self._inbox.list_jobs()
            if job.source == source and job.url not in live_urls
        ]
        return sum(self._inbox.mark_expired(url) for url in gone)
