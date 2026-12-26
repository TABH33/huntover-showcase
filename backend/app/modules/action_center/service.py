from dataclasses import dataclass
from datetime import UTC, datetime

from app.modules.action_center.items import (
    activity_items,
    follow_up_item,
    quick_apply_item,
    ready_item,
    review_item,
    stage_items,
    waiting_items,
)
from app.modules.action_center.schemas import ActionItem
from app.modules.answers import AnswerBankService
from app.modules.applied import AppliedJobsService
from app.modules.documents import DocumentService, LetterRecord
from app.modules.email_watcher import ReviewQueue
from app.modules.followups import FollowUpService
from app.modules.inbox import JobRecord
from app.modules.scoring import ScoringRules, ScoringService
from app.modules.tracker import TrackerService


@dataclass(frozen=True)
class ActionRules:
    threshold: int
    quick_apply_limit: int
    ready_limit: int
    follow_up_days: int
    scoring: ScoringRules


@dataclass(frozen=True)
class ApplicationSources:
    tracker: TrackerService
    follow_ups: FollowUpService
    review: ReviewQueue


@dataclass(frozen=True)
class CandidateSources:
    scoring: ScoringService
    applied: AppliedJobsService
    documents: DocumentService


@dataclass(frozen=True)
class ActionSources:
    applications: ApplicationSources
    candidates: CandidateSources
    answers: AnswerBankService


class ActionCenterService:
    """One queue of everything waiting for the owner, most urgent first."""

    def __init__(self, sources: ActionSources, rules: ActionRules) -> None:
        self._sources = sources
        self._rules = rules

    def list_items(self) -> list[ActionItem]:
        applications = self._sources.applications.tracker.list_applications(None)
        candidates = self._candidate_jobs()
        items = [
            *activity_items(applications),
            *stage_items(applications),
            *waiting_items(applications),
            *self._ready_items([job for job in candidates if not job.thin_ad]),
            *self._follow_up_items(),
            *self._quick_apply_items([job for job in candidates if job.thin_ad]),
            *[review_item(item) for item in self._sources.applications.review.list_items()],
        ]
        return sorted(items, key=lambda item: not item.pinned)

    def _candidate_jobs(self) -> list[JobRecord]:
        qualified = self._sources.candidates.scoring.qualified_jobs(self._rules.threshold)
        return self._sources.candidates.applied.recommendable(qualified)

    def _ready_items(self, jobs: list[JobRecord]) -> list[ActionItem]:
        answers = self._sources.answers.read_book()
        items = [ready_item(job, self._latest_letter(job), answers) for job in jobs]
        with_letter = [item for item in items if item.letter_ready]
        without = [item for item in items if not item.letter_ready]
        ordered = [*with_letter, *without]
        pinned = [item for item in ordered if item.pinned]
        others = [item for item in ordered if not item.pinned]
        return [*pinned, *others[: self._rules.ready_limit]]

    def _quick_apply_items(self, jobs: list[JobRecord]) -> list[ActionItem]:
        answers = self._sources.answers.read_book()
        items = []
        for job in jobs:
            letter = self._latest_letter(job)
            if job.resolver_checked_at is not None and letter is not None:
                items.append(quick_apply_item(job, letter, answers))
        return items[: self._rules.quick_apply_limit]

    def _latest_letter(self, job: JobRecord) -> LetterRecord | None:
        written = [
            letter
            for letter in self._sources.candidates.documents.list_letters(job.id)
            if letter.text_deleted_at is None
        ]
        return written[-1] if written else None

    def _follow_up_items(self) -> list[ActionItem]:
        now = datetime.now(UTC)
        return [
            follow_up_item(item, self._days_waiting(item.applied_on, now))
            for item in self._sources.applications.follow_ups.list_drafts()
        ]

    def _days_waiting(self, applied_on, now: datetime) -> int:
        return (now.date() - applied_on).days if applied_on else self._rules.follow_up_days
