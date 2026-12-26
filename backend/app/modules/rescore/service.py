from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from app.core.errors import AiReplyError, AiUnavailableError, HuntOverError
from app.modules.applied import AppliedJobsService
from app.modules.background import BackgroundTask
from app.modules.inbox import InboxService, JobRecord
from app.modules.rescore.repository import RescoreRepository
from app.modules.rescore.schemas import RankedJob, RescoreRunRecord, RescoreSummary, ScoreMove
from app.modules.scoring import ScoringRules, ScoringService

CONSECUTIVE_FAILURE_LIMIT = 5
MOVERS_SHOWN = 5
TOP_SHOWN = 10

StepListener = Callable[[str], None]


def ignore_step(step: str) -> None:
    """Default listener for callers that do not show progress."""


class RescoreLauncher(Protocol):
    def launch(self, minimum_score: int) -> BackgroundTask:
        """Starts a full re-score in the background."""
        ...


@dataclass(frozen=True)
class RescoreParts:
    scoring: ScoringService
    inbox: InboxService
    applied: AppliedJobsService
    repository: RescoreRepository


class RescoreService:
    """Scores the open jobs again with the local model and keeps what moved, for the report."""

    def __init__(self, parts: RescoreParts, rules: ScoringRules) -> None:
        self._parts = parts
        self._rules = rules

    def run(self, minimum_score: int, progress: StepListener = ignore_step) -> RescoreRunRecord:
        candidates = self._open_jobs(minimum_score)
        run = self._parts.repository.find_unfinished() or self._parts.repository.start(
            len(candidates)
        )
        done = {move.job_id for move in run.moves}
        waiting = [job for job in candidates if job.id not in done]
        failures_in_a_row = 0
        for position, job in enumerate(waiting, start=len(done) + 1):
            progress(f"Re-scoring job {position} of {run.total}")
            if self._rescore(run.id, job):
                failures_in_a_row = 0
            else:
                failures_in_a_row += 1
            if failures_in_a_row >= CONSECUTIVE_FAILURE_LIMIT:
                progress("Stopped: the local model keeps failing; it resumes on the next run")
                return self._parts.repository.find_unfinished() or run
        self._parts.repository.finish(run.id)
        return run

    def summarize_unreported(self) -> RescoreSummary | None:
        run = self._parts.repository.find_unreported()
        if run is None:
            return None
        open_ids = {job.id for job in self._open_scored_jobs()}
        moves = [move for move in run.moves if move.change and move.job_id in open_ids]
        changed = sorted(moves, key=lambda move: move.change)
        risers = [move for move in reversed(changed) if move.change > 0][:MOVERS_SHOWN]
        fallers = [move for move in changed if move.change < 0][:MOVERS_SHOWN]
        return RescoreSummary(
            run_id=run.id,
            rescored=len(run.moves),
            failed=run.failed,
            risers=risers,
            fallers=fallers,
            top_jobs=self._top_jobs(),
        )

    def mark_reported(self, run_id: int) -> None:
        self._parts.repository.mark_reported(run_id)

    def _rescore(self, run_id: int, job: JobRecord) -> bool:
        before = job.fit_score or 0
        try:
            details = self._parts.scoring.score_job(job.id, self._rules)
        except (AiReplyError, AiUnavailableError):
            self._parts.repository.add_failure(run_id)
            return False
        except HuntOverError:
            return True
        move = ScoreMove(
            job_id=job.id, title=job.title, company=job.company, before=before, after=details.score
        )
        self._parts.repository.add_move(run_id, move)
        return True

    def _open_scored_jobs(self) -> list[JobRecord]:
        """Scored jobs that are still worth recommending: not applied to, not closed."""
        scored = [job for job in self._parts.inbox.list_jobs() if job.fit_score is not None]
        return self._parts.applied.recommendable(scored)

    def _open_jobs(self, minimum_score: int) -> list[JobRecord]:
        wanted = [job for job in self._open_scored_jobs() if (job.fit_score or 0) >= minimum_score]
        return sorted(wanted, key=lambda job: -(job.fit_score or 0))

    def _top_jobs(self) -> list[RankedJob]:
        ranked = sorted(self._open_scored_jobs(), key=lambda job: -(job.fit_score or 0))
        return [
            RankedJob(score=job.fit_score or 0, title=job.title, company=job.company)
            for job in ranked[:TOP_SHOWN]
        ]
