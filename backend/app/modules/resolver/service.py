import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.adapters.ats_boards import AtsBoardReader, BoardJob
from app.adapters.employer_pages import FetchedPage, PageFetcher
from app.adapters.rendered_pages import NoPageFetcher
from app.adapters.web_reader import TOP_LEVEL_DOMAINS, read_title
from app.adapters.web_search import NoWebSearch, WebSearch
from app.core.errors import AtsBoardError, WebSearchError
from app.core.job_text import (
    MINIMUM_AD_CHARACTERS,
    company_key,
    is_same_role,
    is_stub_ad,
    short_title,
    squash,
)
from app.db.models import current_time
from app.modules.inbox import InboxService, JobRecord, JobResolution
from app.modules.resolver.pages import (
    AtsReference,
    find_apply_email,
    find_ats,
    find_careers_links,
    find_role_links,
    hostname_root,
    is_portal_only,
    official_site_candidates,
    role_page_candidates,
)
from app.modules.resolver.schemas import (
    APPLY_EMAIL,
    CAREERS_ONLY,
    FULL_AD,
    NO_SITE,
    PORTAL_ONLY,
    ResolverLine,
    ResolverReport,
    ResolverRules,
    ResolverSummary,
)

CAREERS_FALLBACKS = ("/careers", "/jobs")
CONTACT_FALLBACK = "/contact"
CAREERS_PAGES_READ = 2
ROLE_PAGES_READ = 2
AGENCY_NAME = re.compile(r"recruit|talent|staffing|search|people|workforce|personnel", re.I)


@dataclass(frozen=True)
class ResolverSources:
    fetcher: PageFetcher
    boards: list[AtsBoardReader]
    inbox: InboxService
    search: WebSearch = field(default_factory=NoWebSearch)
    rendered: PageFetcher = field(default_factory=NoPageFetcher)


class ResolverService:
    """Finds the employer's own careers page, full ad or application email for a stub-ad job."""

    def __init__(self, sources: ResolverSources, rules: ResolverRules) -> None:
        self._fetcher = sources.fetcher
        self._boards = {reader.name: reader for reader in sources.boards}
        self._inbox = sources.inbox
        self._search = sources.search
        self._rendered = sources.rendered
        self._rules = rules

    def select_jobs(self, jobs: list[JobRecord], now: datetime | None = None) -> list[JobRecord]:
        moment = now or current_time()
        stale_before = moment - timedelta(days=self._rules.recheck_days)
        today = moment.replace(hour=0, minute=0, second=0, microsecond=0)
        done_today = sum(1 for job in jobs if is_after(job.resolver_checked_at, today))
        room = min(self._rules.jobs_per_run, max(0, self._rules.jobs_per_day - done_today))
        due = [
            job
            for job in jobs
            if is_stub_ad(job.description)
            and not job.excluded
            and not is_after(job.resolver_checked_at, stale_before)
        ]
        due.sort(key=lambda job: (-(job.fit_score or 0), -(job.created_at or moment).timestamp()))
        return due[:room]

    def resolve_all(self, jobs: list[JobRecord]) -> ResolverReport:
        report = ResolverReport()
        for job in self.select_jobs(jobs):
            if self._is_out_of_budget():
                break
            resolution = self.resolve(job)
            self._count(report, job, resolution)
        return report

    def resolve(self, job: JobRecord) -> JobResolution:
        home = self._find_site(job.company)
        if home is None:
            resolution = JobResolution(status=NO_SITE)
        else:
            resolution = self._read_employer(job, home)
        if resolution.status != FULL_AD and self._save_searched_ad(job, home):
            resolution = resolution.model_copy(update={"status": FULL_AD})
        self._inbox.record_resolution(job.id, resolution)
        return resolution

    def _is_out_of_budget(self) -> bool:
        return bool(getattr(self._fetcher, "exhausted", False))

    def _read_employer(self, job: JobRecord, home: FetchedPage) -> JobResolution:
        careers = self._read_careers_pages(home)
        pages = [home, *careers]
        ats = find_ats(pages)
        email = None
        if not is_portal_only(pages):
            email = find_apply_email(self._with_contact(job, home, pages), home.url)
        portal_only = is_portal_only(pages)
        found = JobResolution(
            status=CAREERS_ONLY,
            careers_url=careers[0].url if careers else "",
            ats_kind=ats.kind if ats else "",
            apply_email="" if email is None else email.address,
            apply_email_source="" if email is None else email.source_url,
            apply_email_context="" if email is None else email.context,
            apply_email_speculative=email is not None and email.speculative,
            portal_only=portal_only,
        )
        if self._save_full_ad(job, ats) or self._save_page_ad(job, pages, self._fetcher):
            return found.model_copy(update={"status": FULL_AD})
        rendered = self._read_rendered(job, careers) if self._has_no_listings(job, pages) else None
        if rendered is not None:
            return found.model_copy(update=rendered)
        if portal_only:
            return found.model_copy(update={"status": PORTAL_ONLY})
        return found.model_copy(update={"status": APPLY_EMAIL if email else CAREERS_ONLY})

    def _find_site(self, company: str) -> FetchedPage | None:
        return self._find_by_search(company) or self._find_by_guess(company)

    def _find_by_search(self, company: str) -> FetchedPage | None:
        key = company_key(company)
        try:
            hits = (
                self._search.search(f"{company} Australia official website careers") if key else []
            )
        except WebSearchError:
            return None
        for address in official_site_candidates(hits, key):
            page = self._fetcher.fetch(address)
            if page is not None and key in squash(f"{read_title(page.html)} {page.text}"):
                return page
        return None

    def _find_by_guess(self, company: str) -> FetchedPage | None:
        key = company_key(company)
        for ending in TOP_LEVEL_DOMAINS if key else ():
            page = self._fetcher.fetch(f"https://{key}{ending}/")
            if page is not None and key in squash(f"{read_title(page.html)} {page.text}"):
                return page
        return None

    def _read_careers_pages(self, home: FetchedPage) -> list[FetchedPage]:
        addresses = find_careers_links(home)
        if not addresses:
            addresses = [home.url.rstrip("/") + path for path in CAREERS_FALLBACKS]
        pages = (self._fetcher.fetch(address) for address in addresses[:CAREERS_PAGES_READ])
        return [page for page in pages if page is not None]

    def _with_contact(
        self, job: JobRecord, home: FetchedPage, pages: list[FetchedPage]
    ) -> list[FetchedPage]:
        if not AGENCY_NAME.search(job.company):
            return pages
        contact = self._fetcher.fetch(home.url.rstrip("/") + CONTACT_FALLBACK)
        return pages if contact is None else [*pages, contact]

    def _save_full_ad(self, job: JobRecord, ats: AtsReference | None) -> bool:
        reader = None if ats is None else self._boards.get(ats.kind)
        if ats is None or reader is None:
            return False
        try:
            postings = reader.fetch(ats.slug)
        except AtsBoardError:
            return False
        posting = find_posting(postings, squash(short_title(job.title)))
        if posting is None or len(posting.description) < MINIMUM_AD_CHARACTERS:
            return False
        self._inbox.record_full_description(job.id, posting.description)
        return True

    @staticmethod
    def _has_no_listings(job: JobRecord, pages: list[FetchedPage]) -> bool:
        wanted = squash(short_title(job.title))
        return find_ats(pages) is None and not find_role_links(pages, wanted, 1)

    def _read_rendered(self, job: JobRecord, careers: list[FetchedPage]) -> dict | None:
        """Second look at careers pages that build their job list with JavaScript."""
        pages = [page for page in map(self._fetch_rendered, careers) if page is not None]
        ats = find_ats(pages)
        if self._save_full_ad(job, ats) or self._save_page_ad(job, pages, self._rendered):
            return {"status": FULL_AD, "ats_kind": ats.kind if ats else ""}
        return None if ats is None else {"ats_kind": ats.kind}

    def _fetch_rendered(self, page: FetchedPage) -> FetchedPage | None:
        return self._rendered.fetch(page.url)

    def _save_searched_ad(self, job: JobRecord, home: FetchedPage | None) -> bool:
        key = company_key(job.company)
        wanted = squash(short_title(job.title))
        site_root = hostname_root(home.url) if home else ""
        try:
            hits = self._search.search(f"{short_title(job.title)} {job.company} Australia job")
        except WebSearchError:
            return False
        for address in role_page_candidates(hits, key, site_root):
            posting = self._read_ad_page(address)
            if posting is None or wanted not in squash(
                f"{read_title(posting.html)} {posting.text}"
            ):
                continue
            if key in squash(f"{posting.url} {posting.text}"):
                self._inbox.record_full_description(job.id, posting.text)
                return True
        return False

    def _read_ad_page(self, address: str) -> FetchedPage | None:
        page = self._fetcher.fetch(address)
        if page is not None and len(page.text) >= MINIMUM_AD_CHARACTERS:
            return page
        rendered = self._rendered.fetch(address)
        if rendered is not None and len(rendered.text) >= MINIMUM_AD_CHARACTERS:
            return rendered
        return None

    def _save_page_ad(self, job: JobRecord, pages: list[FetchedPage], fetcher: PageFetcher) -> bool:
        wanted = squash(short_title(job.title))
        for address in find_role_links(pages, wanted, ROLE_PAGES_READ):
            posting = fetcher.fetch(address)
            if posting is None or len(posting.text) < MINIMUM_AD_CHARACTERS:
                continue
            if wanted in squash(posting.text) or wanted in squash(read_title(posting.html)):
                self._inbox.record_full_description(job.id, posting.text)
                return True
        return False

    @staticmethod
    def _count(report: ResolverReport, job: JobRecord, resolution: JobResolution) -> None:
        report.checked += 1
        report.lines.append(
            ResolverLine(
                job_id=job.id,
                title=job.title,
                company=job.company,
                status=resolution.status,
                apply_email=resolution.apply_email,
                ats_kind=resolution.ats_kind,
            )
        )
        if resolution.status == FULL_AD:
            report.full_ads += 1
            report.full_ad_job_ids.append(job.id)
        if resolution.apply_email:
            report.emails += 1
        if resolution.portal_only:
            report.portal_only += 1
        if resolution.status in (CAREERS_ONLY, NO_SITE):
            report.nothing_found += 1


def find_posting(postings: list[BoardJob], wanted: str) -> BoardJob | None:
    return next((item for item in postings if is_same_role(wanted, item.title)), None)


def is_after(moment: datetime | None, limit: datetime) -> bool:
    return moment is not None and moment >= limit


class NoResolver:
    def resolve_all(self, jobs: list[JobRecord]) -> ResolverReport:
        return ResolverReport()


def summarize(jobs: list[JobRecord]) -> ResolverSummary:
    checked = [job for job in jobs if job.resolver_checked_at is not None]
    return ResolverSummary(
        checked=len(checked),
        full_ads=sum(1 for job in checked if job.resolver_status == FULL_AD),
        emails=sum(1 for job in checked if job.apply_email),
        portal_only=sum(1 for job in checked if job.portal_only),
        waiting=sum(
            1 for job in jobs if is_stub_ad(job.description) and not job.resolver_checked_at
        ),
    )
