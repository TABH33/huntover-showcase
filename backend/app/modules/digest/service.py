from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.db.models import current_time
from app.modules.action_center import ActionCenterService, ActionItem, ActionKind
from app.modules.ai import UsageGuard, UsageSummary
from app.modules.applied import AppliedJobsService
from app.modules.digest.schemas import DailyTarget, Digest, UsageDigest, WaitingDigest
from app.modules.inbox import JobRecord
from app.modules.scoring import ScoringService
from app.modules.tracker import ReplyEvent, TrackerService

ACTIVITY_STATUS = "employer_activity"


@dataclass(frozen=True)
class DailyTargetRules:
    target: int
    min_fit_score: int
    timezone: str


@dataclass(frozen=True)
class DigestRules:
    threshold: int
    window_days: int
    top_limit: int
    target: DailyTargetRules
    clock: Callable[[], datetime] = current_time


@dataclass(frozen=True)
class DigestSources:
    actions: ActionCenterService
    tracker: TrackerService
    usage: UsageGuard


@dataclass(frozen=True)
class JobSources:
    scoring: ScoringService
    applied: AppliedJobsService


class DigestService:
    """What changed since yesterday: new matches, waiting work, replies and premium spend."""

    def __init__(self, sources: DigestSources, jobs: JobSources, rules: DigestRules) -> None:
        self._sources = sources
        self._jobs = jobs
        self._rules = rules

    def build(self) -> Digest:
        now = self._rules.clock()
        since = now - timedelta(days=self._rules.window_days)
        top = self._top_jobs()
        return Digest(
            generated_at=now,
            new_top_jobs=[job for job in top if is_newer_than(job, since)][: self._rules.top_limit],
            top_jobs=top[: self._rules.top_limit],
            waiting=describe_waiting(self._sources.actions.list_items()),
            replies=self._replies_since(since),
            usage=describe_usage(self._sources.usage.summarize()),
            daily_target=self._daily_target(now, top),
        )

    def _daily_target(self, now: datetime, top: list[JobRecord]) -> DailyTarget:
        rules = self._rules.target
        zone = ZoneInfo(rules.timezone)
        today = now.astimezone(zone).date()
        applied_today = [
            application
            for application in self._sources.tracker.list_applications(None)
            if application.applied_at is not None
            and application.applied_at.astimezone(zone).date() == today
        ]
        eligible = [job for job in top if (job.fit_score or 0) >= rules.min_fit_score]
        return DailyTarget(
            target=rules.target,
            applied_today=len(applied_today),
            min_fit_score=rules.min_fit_score,
            eligible_jobs=len(eligible),
        )

    def _top_jobs(self) -> list[JobRecord]:
        qualified = self._jobs.scoring.qualified_jobs(self._rules.threshold)
        return self._jobs.applied.recommendable(qualified)

    def _replies_since(self, since: datetime) -> list[ReplyEvent]:
        replies = self._sources.tracker.list_replies_since(since)
        answered = {reply.application_id for reply in replies}
        flagged = [
            ReplyEvent(
                application_id=application.id,
                title=application.title,
                company=application.company,
                status=ACTIVITY_STATUS,
                note=application.next_step,
                received_at=application.employer_activity_at,
            )
            for application in self._sources.tracker.list_applications(None)
            if application.employer_activity_at is not None
            and application.employer_activity_at >= since
            and application.id not in answered
        ]
        due = {item.id: item.due_on for item in self._sources.tracker.list_applications(None)}
        dated = [
            reply.model_copy(update={"due_on": due.get(reply.application_id)})
            for reply in [*replies, *flagged]
        ]
        return sorted(dated, key=lambda reply: reply.received_at, reverse=True)


def is_newer_than(job: JobRecord, since: datetime) -> bool:
    return job.created_at is not None and job.created_at >= since


def describe_waiting(items: list[ActionItem]) -> WaitingDigest:
    counts = Counter(item.kind for item in items)
    by_kind = {kind.value: counts.get(kind, 0) for kind in ActionKind}
    return WaitingDigest(total=len(items), by_kind=by_kind)


def describe_usage(summary: UsageSummary) -> UsageDigest:
    return UsageDigest(
        calls_today=summary.today.calls,
        call_cap=summary.caps.premium_calls_per_day,
        tokens_today=summary.today.tokens,
        token_cap=summary.caps.premium_tokens_per_day,
        month_cost_aud=round(summary.this_month.cost_aud, 2),
        month_budget_aud=summary.caps.monthly_budget_aud,
        paused_until=summary.paused_until,
        resumes_at=summary.resumes_at,
    )
