from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from app.core.job_text import company_key
from app.db.models import ApplicationStatus, current_time
from app.modules.analytics.classify import (
    CHANNELS,
    INTERVIEW_STATUSES,
    LIVE_STAGES,
    OTHER_CHANNEL,
    SOURCE_GROUPS,
    channel_of,
    has_replied,
    reply_moment,
    source_group_of,
)
from app.modules.analytics.schemas import (
    AnalyticsOverview,
    ChannelStats,
    CumulativePoint,
    DayCount,
    FitBucket,
    PipelineStats,
    SourceShare,
    TodayStats,
)
from app.modules.inbox import InboxService, JobFacts
from app.modules.tracker import StatusEvent, TrackedApplication, TrackerService

DAYS_PER_WEEK = 7
CHART_DAYS = 14
MONTH_DAYS = 30
PERCENT = 100
MINUTES_PER_HOUR = 60
RANGE_DAYS = {"7d": DAYS_PER_WEEK, "30d": MONTH_DAYS}
FIT_BUCKETS = (
    ("0\u201319", 0, 19, False),
    ("20\u201339", 20, 39, False),
    ("40\u201349", 40, 49, False),
    ("50\u201359", 50, 59, False),
    ("60\u201379", 60, 79, True),
    ("80+", 80, 100, True),
)


@dataclass(frozen=True)
class AnalyticsRules:
    timezone: str
    daily_target: int
    pipeline_hour: int
    minutes_saved_per_application: int = 30
    clock: Callable[[], datetime] = current_time


@dataclass(frozen=True)
class AnalyticsSources:
    tracker: TrackerService
    inbox: InboxService
    emailed_job_ids: Callable[[], frozenset[int]]


@dataclass(frozen=True)
class Window:
    start: date
    end: date

    def days(self) -> list[date]:
        return [
            self.start + timedelta(days=offset)
            for offset in range((self.end - self.start).days + 1)
        ]

    def contains(self, day: date | None) -> bool:
        return day is not None and self.start <= day <= self.end


class AnalyticsService:
    """Counts for the Today and Analytics pages, worked out from jobs, applications and mail."""

    def __init__(self, sources: AnalyticsSources, rules: AnalyticsRules) -> None:
        self._sources = sources
        self._rules = rules
        self._zone = ZoneInfo(rules.timezone)

    def today(self) -> TodayStats:
        today = self._today()
        applied = self._applied()
        month = Window(today - timedelta(days=MONTH_DAYS - 1), today)
        week = Window(today - timedelta(days=DAYS_PER_WEEK - 1), today)
        previous = Window(
            week.start - timedelta(days=DAYS_PER_WEEK), week.start - timedelta(days=1)
        )
        live = [item for item in applied if not item.imported]
        in_month = [item for item in applied if month.contains(self._day_of(item.applied_at))]
        replied = [item for item in in_month if has_replied(item)]
        return TodayStats(
            applied_today=self._count_in(live, Window(today, today)),
            daily_target=self._rules.daily_target,
            applied_this_week=self._count_in(live, week),
            applied_last_week=self._count_in(live, previous),
            week_change_ready=self._has_live_data_since(live, previous.start),
            imported_total=len(applied) - len(live),
            applied_30_days=len(in_month),
            replies_30_days=len(replied),
            response_rate=_rate(len(replied), len(in_month)),
            per_day=self._per_day(applied, Window(today - timedelta(days=CHART_DAYS - 1), today)),
            pipeline=self._pipeline(month, in_month, replied),
            next_run=f"{self._rules.pipeline_hour:02d}:00",
            **self._live_stages(today),
        )

    def _live_stages(self, today: date) -> dict:
        live = [
            item
            for item in self._sources.tracker.list_applications(None)
            if item.status in LIVE_STAGES
        ]
        upcoming = sorted(
            (item for item in live if item.due_on is not None and item.due_on >= today),
            key=lambda item: item.due_on,
        )
        soonest = upcoming[0] if upcoming else None
        return {
            "interviews_and_assessments": len(live),
            "next_due_company": soonest.company if soonest else "",
            "next_due_on": soonest.due_on if soonest else None,
        }

    def overview(self, range_name: str) -> AnalyticsOverview:
        applied = self._applied()
        window = self._window_for(range_name, applied)
        in_range = [item for item in applied if window.contains(self._day_of(item.applied_at))]
        replied = [item for item in in_range if has_replied(item)]
        jobs = self._jobs_in(window if range_name != "all" else None)
        sources = self._source_shares(jobs)
        return AnalyticsOverview(
            range=range_name,
            start=window.start,
            end=window.end,
            applications=len(in_range),
            per_day=self._per_day(applied, window),
            replies=len(replied),
            response_rate=_rate(len(replied), len(in_range)),
            median_days_to_reply=self._median_days(replied),
            hours_saved=self._hours_saved(len(in_range)),
            cumulative=self._cumulative(in_range, window),
            channels=self._channels(in_range),
            fit_histogram=_histogram(jobs),
            sources=sources,
            insight=_insight(sources),
        )

    def _today(self) -> date:
        return self._rules.clock().astimezone(self._zone).date()

    def _day_of(self, moment: datetime | None) -> date | None:
        return None if moment is None else moment.astimezone(self._zone).date()

    def _applied(self) -> list[TrackedApplication]:
        applications = self._sources.tracker.list_applications(None)
        return [
            item
            for item in applications
            if item.status != ApplicationStatus.NEEDS_ACTION and item.applied_at is not None
        ]

    def _count_in(self, applications: list[TrackedApplication], window: Window) -> int:
        return sum(1 for item in applications if window.contains(self._day_of(item.applied_at)))

    def _has_live_data_since(self, live: list[TrackedApplication], start: date) -> bool:
        return any(self._day_of(item.applied_at) <= start for item in live)

    def _per_day(self, applications: list[TrackedApplication], window: Window) -> list[DayCount]:
        live = Counter(self._day_of(item.applied_at) for item in applications if not item.imported)
        imported = Counter(self._day_of(item.applied_at) for item in applications if item.imported)
        return [
            DayCount(day=day, count=live.get(day, 0), imported=imported.get(day, 0))
            for day in window.days()
        ]

    def _window_for(self, range_name: str, applied: list[TrackedApplication]) -> Window:
        today = self._today()
        if range_name in RANGE_DAYS:
            return Window(today - timedelta(days=RANGE_DAYS[range_name] - 1), today)
        days = [self._day_of(item.applied_at) for item in applied]
        return Window(min(days, default=today), today)

    def _jobs_in(self, window: Window | None) -> list[JobFacts]:
        jobs = [job for job in self._sources.inbox.list_job_facts() if not job.excluded]
        if window is None:
            return jobs
        return [job for job in jobs if window.contains(self._day_of(job.created_at))]

    def _pipeline(
        self, window: Window, applied: list[TrackedApplication], replied: list[TrackedApplication]
    ) -> PipelineStats:
        jobs = self._jobs_in(window)
        scores = [job.fit_score for job in jobs if job.fit_score is not None and not job.excluded]
        interviews = [item for item in applied if item.status in INTERVIEW_STATUSES]
        return PipelineStats(
            jobs_found=len(jobs),
            fit_50_plus=sum(1 for score in scores if score >= 50),  # noqa: PLR2004
            fit_60_plus=sum(1 for score in scores if score >= 60),  # noqa: PLR2004
            applied=len(applied),
            replied=len(replied),
            interviews=len(interviews),
        )

    def _cumulative(
        self, applications: list[TrackedApplication], window: Window
    ) -> list[CumulativePoint]:
        counts = Counter(self._day_of(item.applied_at) for item in applications)
        running = 0
        points = []
        for number, day in enumerate(window.days(), start=1):
            running += counts.get(day, 0)
            target = self._rules.daily_target * number
            points.append(CumulativePoint(day=day, applied=running, target=target))
        return points

    def _channels(self, applications: list[TrackedApplication]) -> list[ChannelStats]:
        emailed = self._sources.emailed_job_ids()
        grouped: dict[str, list[TrackedApplication]] = {key: [] for key, _ in CHANNELS}
        for item in applications:
            grouped.setdefault(channel_of(item, emailed), []).append(item)
        labels = dict([*CHANNELS, OTHER_CHANNEL])
        return [
            ChannelStats(
                channel=key,
                label=labels[key],
                applications=len(items),
                replies=sum(1 for item in items if has_replied(item)),
                response_rate=_rate(sum(1 for item in items if has_replied(item)), len(items)),
            )
            for key, items in grouped.items()
            if items or key != OTHER_CHANNEL[0]
        ]

    def _median_days(self, replied: list[TrackedApplication]) -> float | None:
        waits = []
        for item in replied:
            moment = reply_moment(item, self._history(item))
            if moment is not None and item.applied_at is not None:
                waits.append(
                    (moment - item.applied_at).total_seconds() / timedelta(days=1).total_seconds()
                )
        return round(median(waits), 1) if waits else None

    def _history(self, application: TrackedApplication) -> list[StatusEvent]:
        return self._sources.tracker.list_history(application.id)

    def _hours_saved(self, applications: int) -> float:
        return round(applications * self._rules.minutes_saved_per_application / MINUTES_PER_HOUR, 1)

    def _source_shares(self, jobs: list[JobFacts]) -> list[SourceShare]:
        groups: dict[str, list[JobFacts]] = {key: [] for key, _ in SOURCE_GROUPS}
        for job in jobs:
            groups[source_group_of(job.source)].append(job)
        total = len(jobs) or 1
        return [
            SourceShare(
                label=label,
                count=len(groups[key]),
                share=round(len(groups[key]) * PERCENT / total, 1),
                companies=len({company_key(job.company) for job in groups[key]}),
                title_only=sum(1 for job in groups[key] if job.thin_ad),
            )
            for key, label in SOURCE_GROUPS
        ]


def _rate(replies: int, applications: int) -> float | None:
    return round(replies * PERCENT / applications, 1) if applications else None


def _histogram(jobs: list[JobFacts]) -> list[FitBucket]:
    scores = [job.fit_score for job in jobs if job.fit_score is not None and not job.excluded]
    return [
        FitBucket(
            label=label,
            count=sum(1 for score in scores if low <= score <= high),
            worth_applying=worth,
        )
        for label, low, high, worth in FIT_BUCKETS
    ]


def _insight(sources: list[SourceShare]) -> str:
    busy = [source for source in sources if source.count]
    if not busy:
        return "No jobs found in this period yet."
    top = max(busy, key=lambda source: source.count)
    full_ads = round((top.count - top.title_only) * PERCENT / top.count)
    return (
        f"{top.label} bring the most jobs: {top.share:.0f}% of the total, "
        f"{full_ads}% of them with a full ad."
    )
