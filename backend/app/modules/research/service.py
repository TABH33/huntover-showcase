from dataclasses import dataclass
from datetime import timedelta

from app.adapters.company_research import (
    EVIDENCE_VERSION,
    SITE_BASIS,
    CompanyResearch,
    CompanyResearcher,
)
from app.adapters.web_reader import WebReader
from app.core.company_brief import CompanyBrief
from app.core.company_facts import describe_sourced_facts, format_pages, verify_facts
from app.core.errors import AiReplyError, AiUnavailableError
from app.core.job_text import company_key
from app.core.spelling import to_australian
from app.db.models import current_time
from app.modules.inbox import InboxService
from app.modules.research.repository import ResearchCache


@dataclass(frozen=True)
class ResearchSources:
    web: WebReader
    cache: ResearchCache
    cache_days: int


class ResearchService:
    def __init__(
        self, inbox: InboxService, researcher: CompanyResearcher, sources: ResearchSources
    ) -> None:
        self._inbox = inbox
        self._researcher = researcher
        self._sources = sources

    def cached_research(self, job_id: int) -> CompanyResearch | None:
        job = self._inbox.get_job(job_id)
        since = current_time() - timedelta(days=self._sources.cache_days)
        return self._sources.cache.find_since(company_key(job.company), since)

    def research_company(self, job_id: int) -> CompanyResearch:
        job = self._inbox.get_job(job_id)
        key = company_key(job.company)
        now = current_time()
        since = now - timedelta(days=self._sources.cache_days)
        cached = self._sources.cache.find_since(key, since)
        if cached is not None and cached.evidence_version >= EVIDENCE_VERSION:
            return cached
        site = self._sources.web.find_site(job.company)
        pages = self._sources.web.read_pages(site) if site else []
        site_text = format_pages(pages)
        research = self._researcher.research(job.company, job.as_text(), site_text)
        if not site_text:
            return research
        grounded = research.model_copy(
            update={
                "basis": SITE_BASIS.format(day=f"{now:%d %b %Y}"),
                "website": site,
                "facts": verify_facts(research.facts, pages),
                "evidence_version": EVIDENCE_VERSION,
            }
        )
        self._sources.cache.save(key, grounded, now)
        return grounded


class CompanyBriefing:
    """Research for letters: cache first, then the company website; no website, no brief."""

    def __init__(self, research: ResearchService) -> None:
        self._research = research

    def brief_for(self, job_id: int) -> CompanyBrief:
        try:
            found = self._research.research_company(job_id)
        except (AiReplyError, AiUnavailableError):
            return CompanyBrief()
        if not found.website:
            return CompanyBrief()
        notes = to_australian(describe_sourced_facts(found.facts))
        contact = found.hiring_manager if is_known(found.hiring_manager) else ""
        return CompanyBrief(notes, contact)


def is_known(text: str) -> bool:
    return bool(text) and text.strip().lower() not in {"unknown", "n/a", "none"}
