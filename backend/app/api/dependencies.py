from dataclasses import dataclass, replace
from functools import cache
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import Depends

from app.adapters.answer_adapting import AiAnswerAdapter
from app.adapters.ats_boards import AtsBoardReader, build_board_readers
from app.adapters.company_research import AiCompanyResearcher, CompanyResearcher
from app.adapters.cover_letter_file import CoverLetterFile, DocxCoverLetterFile
from app.adapters.cv_store import CvStore, FileCvStore
from app.adapters.embedding import build_ollama_embedder
from app.adapters.employer_pages import PageFetcher, PoliteFetcher
from app.adapters.fit_scoring import AiFitScorer, FitScorer
from app.adapters.follow_up_writing import AiFollowUpWriter, CheckedFollowUpWriter, FollowUpWriter
from app.adapters.letter_fact_check import AiFactChecker, CheckedLetterWriter
from app.adapters.letter_writing import AiLetterWriter, LetterWriter
from app.adapters.web_reader import HttpWebReader, WebReader
from app.api.ai_dependencies import provide_ai_service
from app.api.identity import CurrentUserId, SessionDependency
from app.core.ai import TaskAi
from app.core.config import load_settings
from app.modules.answers import (
    AnswerBankService,
    AnswerTools,
    MeaningMatcher,
    ProfileAnswerBook,
    SqlAnswerRepository,
)
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.documents import DocumentService, DocumentTools, SqlLetterRepository
from app.modules.documents.job_ads import FullAdSource, JobAdFinder
from app.modules.followups import (
    FollowUpRules,
    FollowUpService,
    FollowUpTools,
    SqlFollowUpRepository,
)
from app.modules.inbox import InboxService, SqlJobRepository
from app.modules.profile import ProfileService, SqlProfileRepository
from app.modules.research import (
    CompanyBriefing,
    ResearchService,
    ResearchSources,
    SqlResearchCache,
)
from app.modules.resolver import (
    ResolverRules,
    ResolverService,
    ResolverSources,
    build_rendered_fetcher,
    build_search,
)
from app.modules.scoring import ScoringService
from app.modules.screeners import ScreenerService
from app.modules.tracker import SqlApplicationRepository, TrackerService
from app.modules.watchlist import SqlWatchlistRepository, WatchlistService

BOARD_TIMEOUT_SECONDS = 30
WEB_TIMEOUT_SECONDS = 15

AiDependency = Annotated[TaskAi, Depends(provide_ai_service)]


def provide_profile_service(session: SessionDependency, user_id: CurrentUserId) -> ProfileService:
    return ProfileService(SqlProfileRepository(session, user_id))


def provide_cv_store() -> CvStore:
    return FileCvStore(Path(load_settings().cv_dir))


def provide_tracker_service(session: SessionDependency, user_id: CurrentUserId) -> TrackerService:
    return TrackerService(SqlApplicationRepository(session, user_id))


def provide_applied_service(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
) -> AppliedJobsService:
    rules = AppliedRules(load_settings().applied_company_cooldown_days)
    return AppliedJobsService(tracker, rules)


def provide_inbox_service(session: SessionDependency, user_id: CurrentUserId) -> InboxService:
    return InboxService(SqlJobRepository(session, user_id))


def provide_board_readers() -> list[AtsBoardReader]:
    client = httpx.Client(timeout=BOARD_TIMEOUT_SECONDS, follow_redirects=True)
    return build_board_readers(client)


def provide_watchlist_service(
    session: SessionDependency,
    user_id: CurrentUserId,
    readers: Annotated[list[AtsBoardReader], Depends(provide_board_readers)],
) -> WatchlistService:
    inbox = InboxService(SqlJobRepository(session, user_id))
    return WatchlistService(SqlWatchlistRepository(session, user_id), readers, inbox)


def provide_fit_scorer(ai: AiDependency) -> FitScorer:
    return AiFitScorer(ai)


def provide_company_researcher(ai: AiDependency) -> CompanyResearcher:
    return AiCompanyResearcher(ai)


def provide_letter_writer(ai: AiDependency) -> LetterWriter:
    return CheckedLetterWriter(AiLetterWriter(ai), AiFactChecker(ai))


def provide_cover_letter_file() -> CoverLetterFile:
    return DocxCoverLetterFile(Path(load_settings().documents_dir))


def provide_letter_repository(
    session: SessionDependency, user_id: CurrentUserId
) -> SqlLetterRepository:
    return SqlLetterRepository(session, user_id)


def provide_page_fetcher() -> PageFetcher:
    settings = load_settings()
    return PoliteFetcher(
        httpx.Client(timeout=BOARD_TIMEOUT_SECONDS), settings.resolver_request_budget
    )


def provide_resolver_sources(
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    fetcher: Annotated[PageFetcher, Depends(provide_page_fetcher)],
    boards: Annotated[list[AtsBoardReader], Depends(provide_board_readers)],
) -> ResolverSources:
    return ResolverSources(fetcher, boards, inbox)


def provide_resolver_service(
    sources: Annotated[ResolverSources, Depends(provide_resolver_sources)],
    session: SessionDependency,
    user_id: CurrentUserId,
) -> ResolverService:
    settings = load_settings()
    rules = ResolverRules(
        jobs_per_run=settings.resolver_jobs_per_run, jobs_per_day=settings.resolver_jobs_per_day
    )
    full = replace(
        sources,
        search=build_search(session, user_id, settings),
        rendered=build_rendered_fetcher(sources.fetcher, settings),
    )
    return ResolverService(full, rules)


def provide_scoring_service(
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    scorer: Annotated[FitScorer, Depends(provide_fit_scorer)],
) -> ScoringService:
    return ScoringService(profiles, inbox, scorer)


def provide_web_reader() -> WebReader:
    return HttpWebReader(httpx.Client(timeout=WEB_TIMEOUT_SECONDS, follow_redirects=True))


def provide_research_sources(
    session: SessionDependency,
    user_id: CurrentUserId,
    web: Annotated[WebReader, Depends(provide_web_reader)],
) -> ResearchSources:
    cache = SqlResearchCache(session, user_id)
    return ResearchSources(web, cache, load_settings().research_cache_days)


def provide_research_service(
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    researcher: Annotated[CompanyResearcher, Depends(provide_company_researcher)],
    sources: Annotated[ResearchSources, Depends(provide_research_sources)],
) -> ResearchService:
    return ResearchService(inbox, researcher, sources)


def provide_company_briefing(
    research: Annotated[ResearchService, Depends(provide_research_service)],
) -> CompanyBriefing:
    return CompanyBriefing(research)


@dataclass(frozen=True)
class JobSources:
    briefing: CompanyBriefing
    ads: FullAdSource


def provide_job_sources(
    briefing: Annotated[CompanyBriefing, Depends(provide_company_briefing)],
    web: Annotated[WebReader, Depends(provide_web_reader)],
    boards: Annotated[list[AtsBoardReader], Depends(provide_board_readers)],
) -> JobSources:
    return JobSources(briefing, JobAdFinder(web, boards))


def provide_document_tools(
    writer: Annotated[LetterWriter, Depends(provide_letter_writer)],
    letters: Annotated[SqlLetterRepository, Depends(provide_letter_repository)],
    sources: Annotated[JobSources, Depends(provide_job_sources)],
) -> DocumentTools:
    files = provide_cover_letter_file()
    size = load_settings().letter_batch_size
    return DocumentTools(writer, files, letters, sources.briefing, sources.ads, size)


def provide_document_service(
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
    inbox: Annotated[InboxService, Depends(provide_inbox_service)],
    tools: Annotated[DocumentTools, Depends(provide_document_tools)],
) -> DocumentService:
    return DocumentService(profiles, inbox, tools)


def provide_screener_service(
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
) -> ScreenerService:
    return ScreenerService(profiles)


def provide_answer_repository(
    session: SessionDependency, user_id: CurrentUserId
) -> SqlAnswerRepository:
    return SqlAnswerRepository(session, user_id)


def provide_profile_answer_book(
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
    screeners: Annotated[ScreenerService, Depends(provide_screener_service)],
) -> ProfileAnswerBook:
    return ProfileAnswerBook(profiles, screeners)


@cache
def provide_meaning_matcher() -> MeaningMatcher:
    """One matcher for the process, so question vectors are computed once."""
    settings = load_settings()
    embedder = build_ollama_embedder(settings.ollama_base_url, settings.ollama_embedding_model)
    return MeaningMatcher(embedder, settings.answer_similarity_threshold)


def provide_answer_tools(
    ai: AiDependency, matcher: Annotated[MeaningMatcher | None, Depends(provide_meaning_matcher)]
) -> AnswerTools:
    return AnswerTools(AiAnswerAdapter(ai), matcher)


def provide_answer_service(
    repository: Annotated[SqlAnswerRepository, Depends(provide_answer_repository)],
    profile: Annotated[ProfileAnswerBook, Depends(provide_profile_answer_book)],
    tools: Annotated[AnswerTools, Depends(provide_answer_tools)],
) -> AnswerBankService:
    return AnswerBankService(repository, profile, tools)


def provide_follow_up_writer(ai: AiDependency) -> FollowUpWriter:
    return CheckedFollowUpWriter(AiFollowUpWriter(ai), AiFactChecker(ai))


def provide_follow_up_repository(
    session: SessionDependency, user_id: CurrentUserId
) -> SqlFollowUpRepository:
    return SqlFollowUpRepository(session, user_id)


def provide_follow_up_tools(
    repository: Annotated[SqlFollowUpRepository, Depends(provide_follow_up_repository)],
    writer: Annotated[FollowUpWriter, Depends(provide_follow_up_writer)],
    profiles: Annotated[ProfileService, Depends(provide_profile_service)],
) -> FollowUpTools:
    return FollowUpTools(repository, writer, profiles)


def provide_follow_up_service(
    tracker: Annotated[TrackerService, Depends(provide_tracker_service)],
    tools: Annotated[FollowUpTools, Depends(provide_follow_up_tools)],
) -> FollowUpService:
    settings = load_settings()
    rules = FollowUpRules(settings.follow_up_after_days, settings.follow_up_batch_limit)
    return FollowUpService(tracker, tools, rules)
