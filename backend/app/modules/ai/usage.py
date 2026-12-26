from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from app.adapters.llm_provider import TokenUsage
from app.core.ai import TaskType
from app.db.models import current_time

DAYS_IN_MONTH_WINDOW = 30


@dataclass(frozen=True)
class UsageCaps:
    premium_calls_per_day: int
    premium_tokens_per_day: int
    monthly_budget_aud: float


@dataclass(frozen=True)
class TokenPrice:
    input_aud_per_million: float
    output_aud_per_million: float

    def cost_aud(self, usage: TokenUsage) -> float:
        input_cost = usage.input_tokens * self.input_aud_per_million
        output_cost = usage.output_tokens * self.output_aud_per_million
        return (input_cost + output_cost) / 1_000_000


@dataclass(frozen=True)
class UsagePolicy:
    caps: UsageCaps
    price: TokenPrice
    default_pause: timedelta


@dataclass(frozen=True)
class UsageEntry:
    provider: str
    task: TaskType
    usage: TokenUsage
    cost_aud: float


@dataclass(frozen=True)
class UsageTotals:
    calls: int
    tokens: int
    cost_aud: float
    cache_read_tokens: int = 0


@dataclass(frozen=True)
class UsageRow:
    moment: datetime
    tokens: int
    cost_aud: float


@dataclass(frozen=True)
class QueuedTask:
    task: TaskType
    subject: str
    retry_after: datetime


@dataclass(frozen=True)
class PremiumVerdict:
    allowed: bool
    reason: str = ""


@dataclass(frozen=True)
class UsageSummary:
    caps: UsageCaps
    today: UsageTotals
    this_month: UsageTotals
    paused_until: datetime | None
    resumes_at: datetime | None = None
    premium_mode: str = "none"


class UsageRepository(Protocol):
    def add_entry(self, entry: UsageEntry) -> None: ...

    def totals_since(self, since: datetime) -> UsageTotals: ...

    def list_rows_since(self, since: datetime) -> list[UsageRow]: ...

    def find_pause(self) -> datetime | None: ...

    def save_pause(self, resume_at: datetime) -> None: ...

    def add_queued_task(self, task: QueuedTask) -> None: ...

    def list_queued_tasks(self) -> list[QueuedTask]: ...


class UsageGuard:
    def __init__(
        self,
        repository: UsageRepository,
        policy: UsagePolicy,
        clock: Callable[[], datetime] = current_time,
    ) -> None:
        self._repository = repository
        self._policy = policy
        self._clock = clock

    def check_premium_allowed(self) -> PremiumVerdict:
        paused_until = self._active_pause()
        if paused_until is not None:
            return PremiumVerdict(False, f"premium is paused until {paused_until:%Y-%m-%d %H:%M}")
        summary = self.summarize()
        caps = summary.caps
        if summary.today.calls >= caps.premium_calls_per_day:
            return PremiumVerdict(False, "the daily premium call cap is reached")
        if summary.today.tokens >= caps.premium_tokens_per_day:
            return PremiumVerdict(False, "the daily premium token cap is reached")
        if summary.this_month.cost_aud >= caps.monthly_budget_aud:
            return PremiumVerdict(False, "the monthly premium budget is used up")
        return PremiumVerdict(True)

    def record_premium_call(self, provider: str, task: TaskType, usage: TokenUsage) -> None:
        cost_aud = self._policy.price.cost_aud(usage)
        self._repository.add_entry(UsageEntry(provider, task, usage, cost_aud))

    def pause_premium(self, retry_after: datetime | None) -> datetime:
        resume_at = retry_after or self._clock() + self._policy.default_pause
        self._repository.save_pause(resume_at)
        return resume_at

    def queue_for_premium_retry(self, task: TaskType, subject: str) -> None:
        resume_at = self._active_pause() or self._clock()
        self._repository.add_queued_task(QueuedTask(task, subject, resume_at))

    def summarize(self) -> UsageSummary:
        now = self._clock()
        return UsageSummary(
            caps=self._policy.caps,
            today=self._repository.totals_since(now - timedelta(days=1)),
            this_month=self._repository.totals_since(now - timedelta(days=DAYS_IN_MONTH_WINDOW)),
            paused_until=self._active_pause(),
            resumes_at=self._cap_resume_time(now),
        )

    def _cap_resume_time(self, now: datetime) -> datetime | None:
        """When the oldest counted calls age out far enough for the caps to allow a call again."""
        caps = self._policy.caps
        day = self._repository.list_rows_since(now - timedelta(days=1))
        month = self._repository.list_rows_since(now - timedelta(days=DAYS_IN_MONTH_WINDOW))
        day_window = timedelta(days=1)
        month_window = timedelta(days=DAYS_IN_MONTH_WINDOW)
        limits = [
            CapLimit(day, day_window, lambda row: 1, caps.premium_calls_per_day),
            CapLimit(day, day_window, lambda row: row.tokens, caps.premium_tokens_per_day),
            CapLimit(month, month_window, lambda row: row.cost_aud, caps.monthly_budget_aud),
        ]
        resumes = [resume_time(limit) for limit in limits]
        return max((moment for moment in resumes if moment is not None), default=None)

    def _active_pause(self) -> datetime | None:
        resume_at = self._repository.find_pause()
        if resume_at is None or resume_at <= self._clock():
            return None
        return resume_at


@dataclass(frozen=True)
class CapLimit:
    rows: list[UsageRow]
    window: timedelta
    measure: Callable[[UsageRow], float]
    cap: float


def resume_time(limit: CapLimit) -> datetime | None:
    """Drops the oldest rows until the total is under the cap; None when it already is."""
    total = sum(limit.measure(row) for row in limit.rows)
    resumes_at = None
    for row in sorted(limit.rows, key=lambda item: item.moment):
        if total < limit.cap:
            break
        total -= limit.measure(row)
        resumes_at = row.moment + limit.window
    return resumes_at
