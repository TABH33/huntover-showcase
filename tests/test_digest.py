from datetime import UTC, date, datetime, timedelta

from fastapi.testclient import TestClient

from app.adapters.llm_provider import TokenUsage
from app.core.ai import TaskType
from app.db.models import ApplicationStatus, ChangeSource
from app.modules.action_center import ActionItem, ActionKind
from app.modules.ai import TokenPrice, UsageCaps, UsageGuard, UsagePolicy
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.digest import (
    DailyTargetRules,
    DigestRules,
    DigestService,
    DigestSources,
    JobSources,
)
from app.modules.inbox import FitDetails, InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringService
from app.modules.tracker import ApplicationEdit, NewApplication, StatusUpdate, TrackerService
from fakes import (
    FakeFitScorer,
    InMemoryApplicationRepository,
    InMemoryJobRepository,
    InMemoryProfileRepository,
    InMemoryUsageRepository,
)

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)


class StubActions:
    def __init__(self, items: list[ActionItem]) -> None:
        self._items = items

    def list_items(self) -> list[ActionItem]:
        return self._items


def waiting(kind: ActionKind) -> ActionItem:
    return ActionItem(key=kind.value, kind=kind, title="t", company="c", reason="r")


class Fixture:
    def __init__(self, items: list[ActionItem] | None = None) -> None:
        self.jobs = InMemoryJobRepository()
        self.inbox = InboxService(self.jobs)
        self.tracker = TrackerService(InMemoryApplicationRepository())
        policy = UsagePolicy(
            UsageCaps(20, 200_000, 10.0), TokenPrice(4.5, 22.5), timedelta(hours=5)
        )
        self.guard = UsageGuard(InMemoryUsageRepository(lambda: NOW), policy, lambda: NOW)
        sources = DigestSources(StubActions(items or []), self.tracker, self.guard)
        scoring = ScoringService(
            ProfileService(InMemoryProfileRepository()), self.inbox, FakeFitScorer()
        )
        applied = AppliedJobsService(self.tracker, AppliedRules(30), lambda: NOW)
        self.service = DigestService(
            sources,
            JobSources(scoring, applied),
            DigestRules(60, 1, 5, DailyTargetRules(15, 70, "Australia/Sydney"), lambda: NOW),
        )

    def add_scored_job(self, company: str, created_at: datetime, score: int = 80) -> None:
        job = self.inbox.add_job(NewJob(title="Developer", company=company))
        self.inbox.record_fit(job.id, FitDetails(score=score, reasons=[], missing_skills=[]))
        self.jobs.find(job.id).created_at = created_at


def test_only_jobs_found_in_the_last_day_count_as_new_top_jobs() -> None:
    fixture = Fixture()
    fixture.add_scored_job("Fresh Studio", NOW - timedelta(hours=3))
    fixture.add_scored_job("Old Studio", NOW - timedelta(days=4))

    digest = fixture.service.build()

    assert [job.company for job in digest.new_top_jobs] == ["Fresh Studio"]
    assert {job.company for job in digest.top_jobs} == {"Fresh Studio", "Old Studio"}


def test_jobs_below_the_threshold_are_not_top_jobs() -> None:
    fixture = Fixture()
    fixture.add_scored_job("Weak Studio", NOW, score=40)

    assert fixture.service.build().top_jobs == []


def test_a_reply_carries_the_due_date_of_its_application() -> None:
    fixture = Fixture([])
    application = fixture.tracker.record_application(
        NewApplication(
            title="Graduate Engineer",
            company="Acme",
            status=ApplicationStatus.APPLIED,
        )
    )
    fixture.tracker.edit_application(application.id, ApplicationEdit(due_on=date(2026, 12, 30)))
    fixture.tracker.change_status(
        application.id, StatusUpdate(status=ApplicationStatus.ASSESSMENT, source=ChangeSource.EMAIL)
    )

    digest = fixture.service.build()

    assert [reply.due_on for reply in digest.replies] == [date(2026, 12, 30)]


def test_waiting_work_is_counted_by_kind() -> None:
    items = [
        waiting(ActionKind.QUICK_APPLY),
        waiting(ActionKind.QUICK_APPLY),
        waiting(ActionKind.REVIEW),
    ]

    digest = Fixture(items).service.build()

    assert digest.waiting.total == 3
    assert digest.waiting.by_kind["quick_apply"] == 2
    assert digest.waiting.by_kind["follow_up"] == 0


def test_replies_include_email_changes_and_employer_activity_but_not_manual_edits() -> None:
    fixture = Fixture()
    emailed = fixture.tracker.record_application(
        NewApplication(title="A", company="Emailed Co", status=ApplicationStatus.APPLIED)
    )
    manual = fixture.tracker.record_application(
        NewApplication(title="B", company="Manual Co", status=ApplicationStatus.APPLIED)
    )
    flagged = fixture.tracker.record_application(
        NewApplication(title="C", company="Flagged Co", status=ApplicationStatus.APPLIED)
    )
    fixture.tracker.change_status(
        emailed.id, StatusUpdate(status=ApplicationStatus.INTERVIEW, source=ChangeSource.EMAIL)
    )
    fixture.tracker.change_status(
        manual.id, StatusUpdate(status=ApplicationStatus.WAITING, source=ChangeSource.MANUAL)
    )
    fixture.tracker.edit_application(flagged.id, ApplicationEdit(employer_activity_at=NOW))

    replies = fixture.service.build().replies

    assert {(reply.company, reply.status) for reply in replies} == {
        ("Emailed Co", "interview"),
        ("Flagged Co", "employer_activity"),
    }


def test_usage_is_reported_against_the_caps() -> None:
    fixture = Fixture()
    fixture.guard.record_premium_call("claude", TaskType.COVER_LETTER, TokenUsage(1000, 500))

    usage = fixture.service.build().usage

    assert (usage.calls_today, usage.call_cap) == (1, 20)
    assert (usage.tokens_today, usage.token_cap) == (1500, 200_000)
    assert usage.month_budget_aud == 10.0


def test_the_daily_target_counts_applications_made_today_in_local_time() -> None:
    fixture = Fixture()
    fixture.add_scored_job("Strong Studio", NOW, score=85)
    fixture.add_scored_job("Middling Studio", NOW, score=65)
    for hours_ago in (1, 30):
        fixture.tracker.record_application(
            NewApplication(
                job_id=900 + hours_ago,
                title="Dev",
                company=f"Co {hours_ago}",
                status=ApplicationStatus.APPLIED,
                applied_at=NOW - timedelta(hours=hours_ago),
            )
        )

    target = fixture.service.build().daily_target

    assert (target.target, target.applied_today) == (15, 1)
    assert (target.min_fit_score, target.eligible_jobs) == (70, 1)


def test_the_digest_api_answers_on_an_empty_database(client: TestClient) -> None:
    digest = client.get("/digest").json()

    assert digest["waiting"]["total"] == 0
    assert digest["usage"]["call_cap"] == 20
    assert digest["top_jobs"] == [] and digest["replies"] == []
