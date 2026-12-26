"""Composition root for background work: builds services outside a web request."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from sqlmodel import Session

from app.adapters.application_email_writing import (
    AiApplicationEmailWriter,
    CheckedApplicationEmailWriter,
)
from app.adapters.company_research import AiCompanyResearcher
from app.adapters.cover_letter_file import DocxCoverLetterFile
from app.adapters.cv_files import read_cv_text
from app.adapters.cv_store import FileCvStore
from app.adapters.email_classification import AiEmailClassifier, TemplateFirstClassifier
from app.adapters.employer_pages import PoliteFetcher
from app.adapters.fit_scoring import AiFitScorer
from app.adapters.follow_up_writing import AiFollowUpWriter, CheckedFollowUpWriter
from app.adapters.letter_fact_check import AiFactChecker, CheckedLetterWriter
from app.adapters.letter_writing import AiLetterWriter
from app.adapters.profile_parsing import AiProfileParser
from app.adapters.web_reader import HttpWebReader
from app.api.ai_dependencies import (
    provide_fast_local_provider,
    provide_local_models,
    provide_local_provider,
    provide_model_router,
    provide_premium_provider,
    provide_usage_guard,
    provide_usage_policy,
    provide_writing_local_provider,
)
from app.api.dependencies import provide_board_readers
from app.api.digest_dependencies import provide_digest_service
from app.api.mail_dependencies import (
    MailSetup,
    build_connection_service,
    build_sync_rules,
    provide_mail_providers,
    provide_secret_cipher,
)
from app.api.resolve import resolve_dependency
from app.core.config import load_settings
from app.core.errors import HuntOverError
from app.db.models import ProfileData, current_time
from app.db.session import engine
from app.modules.ai import AiService, LoggingNotifier
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.autopilot import AutopilotSwitch, SqlAutopilotStore, list_running_users
from app.modules.background import BackgroundTask, TaskBoard
from app.modules.documents import (
    DocumentCleanup,
    DocumentRules,
    DocumentService,
    DocumentTools,
    GuardPremiumMeter,
    SqlLetterRepository,
    SqlLetterRunLog,
)
from app.modules.documents.job_ads import JobAdFinder
from app.modules.email_watcher import (
    InboxJobDiscovery,
    MailTriage,
    ReplyScan,
    SqlMailLedger,
    SyncService,
)
from app.modules.emailing import (
    EmailApplicationService,
    EmailConfig,
    EmailParties,
    EmailRules,
    EmailTools,
    SqlOutboxRepository,
)
from app.modules.followups import (
    FollowUpRules,
    FollowUpService,
    FollowUpTools,
    SqlFollowUpRepository,
)
from app.modules.inbox import InboxService, SqlJobRepository
from app.modules.pipeline import (
    PipelineReport,
    PipelineRules,
    PipelineService,
    PipelineState,
    PipelineStatusBoard,
    PipelineSteps,
    StepListener,
)
from app.modules.profile import CvUpload, ProfileImportService, ProfileService, SqlProfileRepository
from app.modules.reports import DailyReportService, ReportRules, ReportSources
from app.modules.rescore import RescoreParts, RescoreService, SqlRescoreRepository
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
from app.modules.scheduler import (
    DailyRunGate,
    SqlRunLedger,
    SqlSyncRunStore,
    SyncJobService,
    SyncRunExecutor,
    latest_slot,
    list_users_with_mail,
    list_users_with_profile,
    mark_stale_runs_failed,
)
from app.modules.scoring import ScoringService, build_scoring_rules
from app.modules.tracker import SqlApplicationRepository, TrackerService
from app.modules.watchlist import (
    AUSTRALIAN_EMPLOYERS,
    BoardDiscovery,
    DiscoveryParts,
    SqlDiscoveryLog,
    SqlWatchlistRepository,
    WatchlistService,
)

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
MISSED_RUN_GRACE_SECONDS = 12 * SECONDS_PER_HOUR
CATCH_UP_INTERVAL_MINUTES = 15
scheduler = BackgroundScheduler(
    timezone=load_settings().scheduler_timezone,
    job_defaults={"coalesce": True, "misfire_grace_time": MISSED_RUN_GRACE_SECONDS},
)
pipeline_board = PipelineStatusBoard()
task_board = TaskBoard()
WEB_TIMEOUT_SECONDS = 15
DISPATCH_INTERVAL_MINUTES = 5
HOURS_PER_DAY = 24


class BackgroundPipelineLauncher:
    def __init__(self, user_id: int) -> None:
        self._user_id = user_id

    def launch(self) -> bool:
        if not self._can_start():
            return False
        scheduler.add_job(execute_pipeline, args=[self._user_id])
        return True

    def launch_backlog(self) -> bool:
        if not self._can_start():
            return False
        scheduler.add_job(execute_backlog_scoring, args=[self._user_id])
        return True

    def _can_start(self) -> bool:
        if pipeline_board.read(self._user_id).state == PipelineState.RUNNING:
            return False
        return not is_autopilot_paused(self._user_id)


CvAction = Callable[[ProfileImportService, CvUpload, Callable[[str], None]], ProfileData]


class BackgroundCvLauncher:
    def __init__(self, user_id: int) -> None:
        self._user_id = user_id

    def import_cv(self, upload: CvUpload) -> BackgroundTask:
        return self._launch("Importing your CV", upload, ProfileImportService.import_cv)

    def replace_cv(self, upload: CvUpload) -> BackgroundTask:
        return self._launch("Replacing your CV", upload, ProfileImportService.replace_cv)

    def _launch(self, label: str, upload: CvUpload, action: CvAction) -> BackgroundTask:
        read_cv_text(upload.filename, upload.data)
        task = task_board.start(self._user_id, "cv", label)
        scheduler.add_job(run_cv_task, args=[task.id, upload, action])
        return task


def run_cv_task(task_id: str, upload: CvUpload, action: CvAction) -> None:
    user_id = upload.user_id
    try:
        with Session(engine) as session:
            service = ProfileImportService(
                AiProfileParser(build_ai(session, user_id)),
                ProfileService(SqlProfileRepository(session, user_id)),
                FileCvStore(Path(load_settings().cv_dir)),
            )
            action(service, upload, lambda step: task_board.update(user_id, task_id, step))
    except Exception as error:  # noqa: BLE001 - a thread must report any failure, not die silently
        logger.exception("CV task %s failed for user %s", task_id, user_id)
        task_board.finish(user_id, task_id, str(error) or type(error).__name__)
        return
    task_board.finish(user_id, task_id)


class BackgroundRescoreLauncher:
    def __init__(self, user_id: int) -> None:
        self._user_id = user_id

    def launch(self, minimum_score: int) -> BackgroundTask:
        task = task_board.start(self._user_id, "rescore", "Re-scoring open jobs")
        scheduler.add_job(run_rescore_task, args=[task.id, self._user_id, minimum_score])
        return task


def run_rescore_task(task_id: str, user_id: int, minimum_score: int) -> None:
    try:
        with Session(engine) as session:
            service = build_rescore_service(session, user_id)
            service.run(minimum_score, lambda step: task_board.update(user_id, task_id, step))
    except Exception as error:  # noqa: BLE001 - a thread must report any failure, not die silently
        logger.exception("Re-score task %s failed for user %s", task_id, user_id)
        task_board.finish(user_id, task_id, str(error) or type(error).__name__)
        return
    task_board.finish(user_id, task_id)


def is_autopilot_paused(user_id: int) -> bool:
    with Session(engine) as session:
        return AutopilotSwitch(SqlAutopilotStore(session, user_id)).is_paused()


def build_ai(session: Session, user_id: int) -> AiService:
    models = provide_local_models(
        provide_local_provider(), provide_fast_local_provider(), provide_writing_local_provider()
    )
    router = provide_model_router(models, provide_premium_provider(user_id))
    guard = provide_usage_guard(session, user_id, provide_usage_policy())
    return AiService(router, guard, LoggingNotifier(user_id))


@dataclass(frozen=True)
class DocumentParts:
    session: Session
    user_id: int
    ai: AiService
    profiles: ProfileService
    inbox: InboxService
    research: ResearchService


def build_documents(parts: DocumentParts) -> DocumentService:
    settings = load_settings()
    web = HttpWebReader(httpx.Client(timeout=WEB_TIMEOUT_SECONDS, follow_redirects=True))
    tools = DocumentTools(
        writer=CheckedLetterWriter(AiLetterWriter(parts.ai), AiFactChecker(parts.ai)),
        files=DocxCoverLetterFile(Path(settings.documents_dir)),
        letters=SqlLetterRepository(parts.session, parts.user_id),
        briefing=CompanyBriefing(parts.research),
        ads=JobAdFinder(web, provide_board_readers()),
        batch_size=settings.letter_batch_size,
        meter=GuardPremiumMeter(
            provide_usage_guard(parts.session, parts.user_id, provide_usage_policy())
        ),
        run_log=SqlLetterRunLog(parts.session, parts.user_id),
    )
    return DocumentService(parts.profiles, parts.inbox, tools)


def build_resolver(session: Session, user_id: int, inbox: InboxService) -> ResolverService:
    settings = load_settings()
    client = httpx.Client(timeout=WEB_TIMEOUT_SECONDS)
    fetcher = PoliteFetcher(client, settings.resolver_request_budget)
    rules = ResolverRules(
        jobs_per_run=settings.resolver_jobs_per_run, jobs_per_day=settings.resolver_jobs_per_day
    )
    search = build_search(session, user_id, settings)
    rendered = build_rendered_fetcher(fetcher, settings)
    sources = ResolverSources(fetcher, provide_board_readers(), inbox, search, rendered)
    return ResolverService(sources, rules)


def build_email_rules() -> EmailRules:
    settings = load_settings()
    return EmailRules(
        enabled=settings.email_apply_enabled,
        daily_cap=settings.email_daily_cap,
        company_cooldown_days=settings.email_company_cooldown_days,
        spacing_minutes=(settings.email_spacing_minutes_min, settings.email_spacing_minutes_max),
        window_hours=(settings.email_window_start_hour, settings.email_window_end_hour),
        timezone=settings.scheduler_timezone,
        preview_days=settings.email_preview_days,
        autopilot_min_fit_score=settings.autopilot_min_fit_score,
        speculative_weekly_cap=settings.speculative_weekly_cap,
        speculative_company_days=settings.speculative_company_days,
    )


def build_email_service(session: Session, user_id: int) -> EmailApplicationService:
    settings = load_settings()
    ai = build_ai(session, user_id)
    inbox = InboxService(SqlJobRepository(session, user_id))
    profiles = ProfileService(SqlProfileRepository(session, user_id))
    tracker = TrackerService(SqlApplicationRepository(session, user_id))
    web = HttpWebReader(httpx.Client(timeout=WEB_TIMEOUT_SECONDS, follow_redirects=True))
    research = ResearchService(
        inbox,
        AiCompanyResearcher(ai),
        ResearchSources(web, SqlResearchCache(session, user_id), settings.research_cache_days),
    )
    documents = build_documents(DocumentParts(session, user_id, ai, profiles, inbox, research))
    applied = AppliedJobsService(tracker, AppliedRules(settings.applied_company_cooldown_days))
    setup = MailSetup(provide_mail_providers(), provide_secret_cipher())
    writer = CheckedApplicationEmailWriter(AiApplicationEmailWriter(ai), AiFactChecker(ai))
    return EmailApplicationService(
        EmailParties(SqlOutboxRepository(session, user_id), inbox, tracker, applied),
        EmailTools(
            profiles,
            writer,
            documents,
            build_connection_service(session, user_id, setup),
            FileCvStore(Path(settings.cv_dir)),
            CheckedFollowUpWriter(AiFollowUpWriter(ai), AiFactChecker(ai)),
        ),
        EmailConfig(build_email_rules(), settings.follow_up_after_days),
    )


def build_discovery(session: Session, user_id: int) -> BoardDiscovery:
    settings = load_settings()
    parts = DiscoveryParts(
        repository=SqlWatchlistRepository(session, user_id),
        readers=provide_board_readers(),
        search=build_search(session, user_id, settings),
        log=SqlDiscoveryLog(session, user_id),
    )
    return BoardDiscovery(parts)


def employers_to_discover() -> list[str]:
    return [*load_settings().watchlist_seed, *AUSTRALIAN_EMPLOYERS]


def run_daily_discovery() -> None:
    limit = load_settings().discovery_names_per_run
    with Session(engine) as session:
        for user_id in list_running_users(session, list_users_with_profile(session)):
            report = build_discovery(session, user_id).discover(employers_to_discover(), limit)
            logger.info("Board discovery for user %s: %s", user_id, report.model_dump_json())


def build_pipeline(session: Session, user_id: int) -> PipelineService:
    settings = load_settings()
    ai = build_ai(session, user_id)
    inbox = InboxService(SqlJobRepository(session, user_id))
    web_client = httpx.Client(timeout=WEB_TIMEOUT_SECONDS, follow_redirects=True)
    sources = ResearchSources(
        HttpWebReader(web_client), SqlResearchCache(session, user_id), settings.research_cache_days
    )
    resolver = build_resolver(session, user_id, inbox)
    research = ResearchService(inbox, AiCompanyResearcher(ai), sources)
    profiles = ProfileService(SqlProfileRepository(session, user_id))
    documents = build_documents(DocumentParts(session, user_id, ai, profiles, inbox, research))
    steps = PipelineSteps(
        watchlist=WatchlistService(
            SqlWatchlistRepository(session, user_id), provide_board_readers(), inbox
        ),
        inbox=inbox,
        scoring=ScoringService(profiles, inbox, AiFitScorer(ai)),
        research=research,
        applied=AppliedJobsService(
            TrackerService(SqlApplicationRepository(session, user_id)),
            AppliedRules(settings.applied_company_cooldown_days),
        ),
        resolver=resolver,
        letters=documents,
    )
    scoring_rules = build_scoring_rules(settings, settings.scoring_batch_limit)
    rules = PipelineRules(
        scoring_rules,
        settings.research_top_matches,
        settings.scoring_backlog_limit,
        settings.title_letters_per_run,
    )
    return PipelineService(steps, rules, lambda: is_autopilot_paused(user_id))


def execute_pipeline(user_id: int) -> None:
    run_on_board(user_id, PipelineService.run)


def execute_backlog_scoring(user_id: int) -> None:
    run_on_board(user_id, PipelineService.score_backlog)


def run_on_board(
    user_id: int, action: Callable[[PipelineService, StepListener], PipelineReport]
) -> None:
    if not pipeline_board.try_start(user_id):
        return
    report = PipelineReport()
    try:
        with Session(engine) as session:
            service = build_pipeline(session, user_id)
            report = action(
                service, lambda step, partial: pipeline_board.update(user_id, step, partial)
            )
    except HuntOverError as error:
        pipeline_board.finish(user_id, report, str(error))
        logger.exception("Pipeline failed for user %s", user_id)
        return
    pipeline_board.finish(user_id, report)
    logger.info("Pipeline report for user %s: %s", user_id, report.model_dump_json())


def build_rescore_service(session: Session, user_id: int) -> RescoreService:
    settings = load_settings()
    inbox = InboxService(SqlJobRepository(session, user_id))
    profiles = ProfileService(SqlProfileRepository(session, user_id))
    tracker = TrackerService(SqlApplicationRepository(session, user_id))
    parts = RescoreParts(
        scoring=ScoringService(profiles, inbox, AiFitScorer(build_ai(session, user_id))),
        inbox=inbox,
        applied=AppliedJobsService(tracker, AppliedRules(settings.applied_company_cooldown_days)),
        repository=SqlRescoreRepository(session, user_id),
    )
    return RescoreService(parts, build_scoring_rules(settings, batch_limit=0))


def build_report_service(session: Session, user_id: int) -> DailyReportService:
    settings = load_settings()
    emails = build_email_service(session, user_id)
    setup = MailSetup(provide_mail_providers(), provide_secret_cipher())
    sources = ReportSources(
        digest=resolve_dependency(provide_digest_service, session, user_id),
        emails=emails,
        profiles=ProfileService(SqlProfileRepository(session, user_id)),
        mailer=build_connection_service(session, user_id, setup),
        rescore=build_rescore_service(session, user_id),
    )
    return DailyReportService(
        sources, ReportRules(settings.dashboard_url, settings.scheduler_timezone)
    )


def send_daily_report(user_id: int) -> None:
    if not load_settings().daily_report_enabled:
        return
    status = pipeline_board.read(user_id)
    failures = [status.error, *status.report.problems] if status.error else status.report.problems
    try:
        with Session(engine) as session:
            build_report_service(session, user_id).send(failures)
    except HuntOverError as error:
        logger.warning("Daily report for user %s was not sent: %s", user_id, error)


def run_daily_pipeline() -> None:
    with Session(engine) as session:
        user_ids = list_running_users(session, list_users_with_profile(session))
    for user_id in user_ids:
        execute_pipeline(user_id)
        send_daily_report(user_id)
    logger.info("Daily pipeline finished for %s user(s)", len(user_ids))


def run_daily_follow_ups() -> None:
    settings = load_settings()
    if not settings.email_apply_enabled:
        return
    rules = FollowUpRules(settings.follow_up_after_days, settings.follow_up_batch_limit)
    with Session(engine) as session:
        for user_id in list_running_users(session, list_users_with_mail(session)):
            service = build_email_service(session, user_id)
            tracker = TrackerService(SqlApplicationRepository(session, user_id))
            setup = MailSetup(provide_mail_providers(), provide_secret_cipher())
            connections = build_connection_service(session, user_id, setup)
            scan = ReplyScan(connections, tracker).scan(service.own_message_ids())
            logger.info("Reply scan for user %s: %s", user_id, scan)
            ai = build_ai(session, user_id)
            tools = FollowUpTools(
                SqlFollowUpRepository(session, user_id),
                CheckedFollowUpWriter(AiFollowUpWriter(ai), AiFactChecker(ai)),
                ProfileService(SqlProfileRepository(session, user_id)),
            )
            due = FollowUpService(tracker, tools, rules).find_due()
            report = service.prepare_follow_ups(due, settings.follow_up_batch_limit)
            logger.info("Follow-ups for user %s: %s", user_id, report.model_dump_json())


def run_email_preparation() -> None:
    settings = load_settings()
    if not settings.email_apply_enabled:
        return
    with Session(engine) as session:
        for user_id in list_running_users(session, list_users_with_mail(session)):
            service = build_email_service(session, user_id)
            inbox = InboxService(SqlJobRepository(session, user_id))
            report = service.prepare_all(inbox.list_jobs(), settings.autopilot_min_fit_score)
            logger.info("Email preparation for user %s: %s", user_id, report.model_dump_json())


def run_email_dispatch() -> None:
    if not load_settings().email_apply_enabled:
        return
    with Session(engine) as session:
        for user_id in list_running_users(session, list_users_with_mail(session)):
            sent = build_email_service(session, user_id).dispatch_due()
            if sent:
                logger.info("Sent application email %s for user %s", sent.id, user_id)


def run_nightly_cleanup() -> None:
    settings = load_settings()
    rules = DocumentRules(
        Path(settings.documents_dir), settings.document_file_days, settings.letter_retention_days
    )
    with Session(engine) as session:
        for user_id in list_users_with_profile(session):
            tracker = TrackerService(SqlApplicationRepository(session, user_id))
            cleanup = DocumentCleanup(SqlLetterRepository(session, user_id), tracker, rules)
            report = cleanup.run(current_time())
            logger.info("Document cleanup for user %s: %s", user_id, report)


def build_sync_service(session: Session, user_id: int, max_messages: int | None) -> SyncService:
    setup = MailSetup(provide_mail_providers(), provide_secret_cipher())
    ai = build_ai(session, user_id)
    tracker = TrackerService(SqlApplicationRepository(session, user_id))
    classifier = TemplateFirstClassifier(AiEmailClassifier(ai))
    discovery = InboxJobDiscovery(InboxService(SqlJobRepository(session, user_id)))
    ledger = SqlMailLedger(session, user_id)
    triage = (
        MailTriage(classifier, tracker, ledger)
        .with_discovery(discovery)
        .with_platform_domains(load_settings().mail_job_sender_domains)
    )
    service = SyncService(
        build_connection_service(session, user_id, setup), triage, build_sync_rules(max_messages)
    )
    return service.with_bounce_handler(build_email_service(session, user_id))


def execute_run(run_id: str, user_id: int, max_messages: int | None) -> None:
    with Session(engine) as session:
        store = SqlSyncRunStore(session, user_id)
        SyncRunExecutor(store, build_sync_service(session, user_id, max_messages)).execute(run_id)


class BackgroundLauncher:
    def __init__(self, user_id: int) -> None:
        self._user_id = user_id

    def launch(self, run_id: str, max_messages: int | None) -> None:
        scheduler.add_job(
            execute_run, args=[run_id, self._user_id, max_messages], id=f"sync-{run_id}"
        )


class InlineLauncher:
    def __init__(self, user_id: int) -> None:
        self._user_id = user_id

    def launch(self, run_id: str, max_messages: int | None) -> None:
        execute_run(run_id, self._user_id, max_messages)


def run_daily_sync() -> None:
    with Session(engine) as session:
        user_ids = list_users_with_mail(session)
        for user_id in user_ids:
            store = SqlSyncRunStore(session, user_id)
            SyncJobService(store, InlineLauncher(user_id)).start()
    logger.info("Daily mail sync finished for %s user(s)", len(user_ids))


@dataclass(frozen=True)
class DailyJob:
    job_id: str
    hour: int
    action: Callable[[], None]


def build_daily_jobs() -> list[DailyJob]:
    settings = load_settings()
    pipeline_hour = settings.daily_pipeline_hour
    return [
        DailyJob("daily-mail-sync", settings.daily_sync_hour, run_daily_sync),
        DailyJob("daily-discovery", (pipeline_hour - 1) % HOURS_PER_DAY, run_daily_discovery),
        DailyJob("daily-pipeline", pipeline_hour, run_daily_pipeline),
        DailyJob("daily-follow-ups", settings.follow_up_hour, run_daily_follow_ups),
        DailyJob("email-preparation", (pipeline_hour + 1) % HOURS_PER_DAY, run_email_preparation),
        DailyJob("nightly-cleanup", settings.nightly_cleanup_hour, run_nightly_cleanup),
    ]


def build_run_gate(session: Session) -> DailyRunGate:
    return DailyRunGate(SqlRunLedger(session), current_time, load_settings().scheduler_timezone)


def run_daily_job(job: DailyJob) -> None:
    with Session(engine) as session:
        if not build_run_gate(session).claim(job.job_id, job.hour):
            logger.info("Daily job %s already ran for this slot", job.job_id)
            return
    logger.info("Running daily job %s", job.job_id)
    job.action()


def run_missed_daily_jobs() -> None:
    """Runs, once and oldest slot first, the daily jobs whose slot passed while nothing ran."""
    jobs = build_daily_jobs()
    with Session(engine) as session:
        gate = build_run_gate(session)
        missed = [job for job in jobs if gate.is_missed(job.job_id, job.hour)]
    zone = load_settings().scheduler_timezone
    for job in sorted(missed, key=lambda item: latest_slot(current_time(), item.hour, zone)):
        logger.warning("Catching up the missed daily job %s", job.job_id)
        run_daily_job(job)


def start_background_jobs() -> None:
    daily_jobs = build_daily_jobs()
    with Session(engine) as session:
        mark_stale_runs_failed(session, current_time())
        gate = build_run_gate(session)
        for job in daily_jobs:
            gate.start_counting_from_now(job.job_id)
    for job in daily_jobs:
        scheduler.add_job(
            run_daily_job,
            CronTrigger(hour=job.hour),
            args=[job],
            id=job.job_id,
            replace_existing=True,
        )
    scheduler.add_job(
        run_email_dispatch,
        IntervalTrigger(minutes=DISPATCH_INTERVAL_MINUTES),
        id="email-dispatch",
        replace_existing=True,
    )
    scheduler.add_job(
        run_missed_daily_jobs,
        IntervalTrigger(minutes=CATCH_UP_INTERVAL_MINUTES),
        id="catch-up-missed-runs",
        next_run_time=current_time(),
        replace_existing=True,
    )
    scheduler.start()


def stop_background_jobs() -> None:
    scheduler.shutdown(wait=False)
