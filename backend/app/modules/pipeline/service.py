from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from app.core.errors import AiReplyError, HuntOverError, ProfileNotFoundError
from app.modules.applied import AppliedJobsService
from app.modules.documents import DocumentService, NoLetters
from app.modules.inbox import InboxService, JobRecord
from app.modules.pipeline.schemas import PipelineReport
from app.modules.research import ResearchService
from app.modules.resolver import NoResolver, ResolverService
from app.modules.scoring import ScoringRules, ScoringService
from app.modules.watchlist import WatchlistService


class PipelineLauncher(Protocol):
    def launch(self) -> bool:
        """Starts a background run; False when one is already running."""
        ...

    def launch_backlog(self) -> bool:
        """Starts a background run that only scores the waiting jobs."""
        ...


StepListener = Callable[[str, PipelineReport], None]
PauseCheck = Callable[[], bool]


def never_paused() -> bool:
    return False


def ignore_step(step: str, report: PipelineReport) -> None:
    """Default listener for callers that do not track progress."""


@dataclass(frozen=True)
class PipelineSteps:
    watchlist: WatchlistService
    inbox: InboxService
    scoring: ScoringService
    research: ResearchService
    applied: AppliedJobsService
    resolver: ResolverService | NoResolver = field(default_factory=NoResolver)
    letters: DocumentService | NoLetters = field(default_factory=NoLetters)


@dataclass(frozen=True)
class PipelineRules:
    scoring: ScoringRules
    research_limit: int
    backlog_limit: int
    title_letter_limit: int = 0


class PipelineService:
    """The daily run: new jobs from the boards, a tidy inbox, scores, research on the best."""

    def __init__(
        self, steps: PipelineSteps, rules: PipelineRules, is_paused: PauseCheck = never_paused
    ) -> None:
        self._steps = steps
        self._rules = rules
        self._is_paused = is_paused

    def run(self, on_step: StepListener = ignore_step) -> PipelineReport:
        report = PipelineReport()
        on_step("fetching job boards", report)
        report.boards = self._steps.watchlist.fetch_all()
        on_step("cleaning the inbox", report)
        report.cleaning = self._steps.inbox.clean()
        if self._stopped_by_pause(report):
            return report
        on_step("looking for full ads on employer sites", report)
        report.resolver = self._steps.resolver.resolve_all(self._open_jobs())
        if self._stopped_by_pause(report):
            return report
        on_step("scoring jobs", report)
        try:
            report.scoring = self._steps.scoring.score_new(
                self._scoring_rules(self._rules.scoring.batch_limit)
            )
            self._rescore_resolved(report)
            if self._stopped_by_pause(report):
                return report
            on_step("writing title-based letters", report)
            self._write_title_based_letters(report)
            if self._stopped_by_pause(report):
                return report
            on_step("researching top matches", report)
            report.researched = self._research_top(report)
        except ProfileNotFoundError:
            report.problems.append("No profile yet: import a CV to score jobs.")
        return report

    def _stopped_by_pause(self, report: PipelineReport) -> bool:
        if not self._is_paused():
            return False
        report.problems.append("Autopilot was paused: the run stopped early.")
        return True

    def score_backlog(self, on_step: StepListener = ignore_step) -> PipelineReport:
        report = PipelineReport()
        on_step("scoring the backlog", report)
        try:
            report.scoring = self._steps.scoring.score_new(
                self._scoring_rules(self._rules.backlog_limit)
            )
        except ProfileNotFoundError:
            report.problems.append("No profile yet: import a CV to score jobs.")
        return report

    def _open_jobs(self) -> list[JobRecord]:
        return self._steps.applied.recommendable(self._steps.inbox.list_jobs())

    def _write_title_based_letters(self, report: PipelineReport) -> None:
        qualified = self._steps.scoring.qualified_jobs(self._rules.scoring.threshold)
        wanted = self._steps.applied.recommendable(qualified)
        written = self._steps.letters.write_title_based_letters(
            wanted, self._rules.title_letter_limit
        )
        report.title_letters = written.written
        report.problems.extend(written.problems)

    def _rescore_resolved(self, report: PipelineReport) -> None:
        already_scored = {job.id for job in self._steps.inbox.list_jobs() if job.fit_score}
        rules = self._rules.scoring.model_copy(update={"batch_limit": 1})
        for job_id in report.resolver.full_ad_job_ids:
            if job_id in already_scored:
                self._steps.scoring.score_job(job_id, rules)

    def _scoring_rules(self, batch_limit: int) -> ScoringRules:
        waiting = self._steps.scoring.waiting_jobs()
        skipped = self._steps.applied.applied_job_ids(waiting)
        return self._rules.scoring.model_copy(
            update={"batch_limit": batch_limit, "skip_job_ids": skipped}
        )

    def _research_top(self, report: PipelineReport) -> int:
        qualified = self._steps.scoring.qualified_jobs(self._rules.scoring.threshold)
        top = self._steps.applied.recommendable(qualified)[: self._rules.research_limit]
        researched = 0
        for job in top:
            try:
                self._steps.research.research_company(job.id)
                researched += 1
            except (AiReplyError, HuntOverError) as error:
                report.problems.append(f"research for job {job.id}: {error}")
        return researched
