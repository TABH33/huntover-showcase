from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.db.models import ApplicationStatus
from app.modules.analytics import AnalyticsRules, AnalyticsService, AnalyticsSources
from app.modules.inbox import FitDetails, InboxService, NewJob
from app.modules.tracker import ApplicationEdit, NewApplication, TrackerService
from fakes import InMemoryApplicationRepository, InMemoryJobRepository

NOW = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)  # 13:00 on 25 December in Sydney
RULES = AnalyticsRules("Australia/Sydney", 15, 20, clock=lambda: NOW)


def days_ago(days: int, hours: int = 0) -> datetime:
    return NOW - timedelta(days=days, hours=hours)


class Rig:
    def __init__(self, emailed: frozenset[int] = frozenset()) -> None:
        self.tracker = TrackerService(InMemoryApplicationRepository())
        self.inbox = InboxService(InMemoryJobRepository())
        sources = AnalyticsSources(self.tracker, self.inbox, lambda: emailed)
        self.service = AnalyticsService(sources, RULES)

    def apply(self, days: int, source: str = "seek", job_id: int = 0, **fields) -> int:
        new = NewApplication(
            job_id=job_id or None,
            title="Developer",
            company="Acme",
            source=source,
            status=fields.pop("status", ApplicationStatus.APPLIED),
            applied_at=days_ago(days),
            **fields,
        )
        return self.tracker.record_application(new).id

    def job(self, title: str, score: int, source: str):
        job = self.inbox.add_job(NewJob(title=title, company=f"{title} Ltd", source=source))
        self.inbox.record_fit(job.id, FitDetails(score=score, reasons=[], missing_skills=[]))
        self.inbox.get_job(job.id).created_at = days_ago(1)
        return job

    def age(self, job_id: int, days: int) -> None:
        self.inbox.get_job(job_id).created_at = days_ago(days)


def test_today_counts_applications_made_today_in_sydney_time() -> None:
    rig = Rig()
    rig.apply(0)
    rig.apply(0)
    rig.apply(1)

    stats = rig.service.today()

    assert (stats.applied_today, stats.daily_target) == (2, 15)


def test_this_week_is_compared_with_the_week_before() -> None:
    rig = Rig()
    for days in (0, 2, 5):
        rig.apply(days)
    for days in (8, 9, 12, 13):
        rig.apply(days)
    rig.apply(20)

    stats = rig.service.today()

    assert (stats.applied_this_week, stats.applied_last_week) == (3, 4)


def test_a_waiting_application_that_was_never_sent_is_not_counted() -> None:
    rig = Rig()
    rig.tracker.record_application(
        NewApplication(title="x", company="y", status=ApplicationStatus.NEEDS_ACTION)
    )

    assert rig.service.today().applied_30_days == 0


def test_replies_include_rejections_interviews_and_employer_messages() -> None:
    rig = Rig()
    rig.apply(3)
    rig.apply(4, status=ApplicationStatus.REJECTED)
    rig.apply(5, status=ApplicationStatus.INTERVIEW)
    exchanged = rig.apply(6)
    rig.tracker.edit_application(exchanged, ApplicationEdit(last_exchange_at=days_ago(2)))

    stats = rig.service.today()

    assert (stats.applied_30_days, stats.replies_30_days, stats.response_rate) == (4, 3, 75.0)


def test_a_response_rate_needs_at_least_one_application() -> None:
    assert Rig().service.today().response_rate is None


def test_the_chart_lists_fourteen_days_ending_today() -> None:
    rig = Rig()
    rig.apply(0)
    rig.apply(13)

    days = rig.service.today().per_day

    assert (len(days), days[0].count, days[-1].count) == (14, 1, 1)
    assert days[-1].day.isoformat() == "2026-12-25"


def test_the_pipeline_counts_this_months_open_jobs_by_fit() -> None:
    rig = Rig()
    rig.job("A", 85, "greenhouse")
    rig.job("B", 55, "seek_alert")
    rig.job("C", 20, "seek_alert")
    dismissed = rig.job("D", 90, "seek_alert")
    rig.inbox.dismiss(dismissed.id)
    rig.age(rig.job("Old", 90, "seek_alert").id, 60)
    rig.apply(2)
    rig.apply(3, status=ApplicationStatus.INTERVIEW)

    pipeline = rig.service.today().pipeline

    assert (pipeline.jobs_found, pipeline.fit_50_plus, pipeline.fit_60_plus) == (3, 2, 1)
    assert (pipeline.applied, pipeline.replied, pipeline.interviews) == (2, 1, 1)


def test_the_next_pipeline_run_is_the_configured_hour() -> None:
    assert Rig().service.today().next_run == "20:00"


def test_the_range_filter_limits_applications_to_the_window() -> None:
    rig = Rig()
    rig.apply(1)
    rig.apply(6)
    rig.apply(10)
    rig.apply(40)

    counts = {name: rig.service.overview(name).applications for name in ("7d", "30d", "all")}

    assert counts == {"7d": 2, "30d": 3, "all": 4}


def test_the_all_time_window_starts_at_the_first_application() -> None:
    rig = Rig()
    rig.apply(40)

    overview = rig.service.overview("all")

    assert overview.start == (NOW - timedelta(days=40)).date()
    assert overview.cumulative[-1].applied == 1


def test_the_cumulative_line_rises_and_the_target_pace_is_a_straight_line() -> None:
    rig = Rig()
    rig.apply(0)
    rig.apply(0)
    rig.apply(1)

    points = rig.service.overview("7d").cumulative

    assert [point.applied for point in points] == [0, 0, 0, 0, 0, 1, 3]
    assert [point.target for point in points] == [15, 30, 45, 60, 75, 90, 105]


def test_median_days_to_reply_uses_the_first_sign_of_a_reply() -> None:
    rig = Rig()
    quick = rig.apply(10)
    slow = rig.apply(12)
    rig.tracker.edit_application(quick, ApplicationEdit(last_exchange_at=days_ago(8)))
    rig.tracker.edit_application(slow, ApplicationEdit(employer_activity_at=days_ago(2)))

    assert rig.service.overview("30d").median_days_to_reply == 6.0


def test_no_median_is_given_before_any_reply() -> None:
    rig = Rig()
    rig.apply(2)

    assert rig.service.overview("30d").median_days_to_reply is None


def test_time_saved_is_half_an_hour_per_application() -> None:
    rig = Rig()
    for days in range(4):
        rig.apply(days)

    assert rig.service.overview("30d").hours_saved == 2.0


def test_applications_are_grouped_by_channel_with_direct_email_taking_priority() -> None:
    rig = Rig(emailed=frozenset({7}))
    rig.apply(1, source="lever:acme", job_id=7)
    rig.apply(2, source="greenhouse:acme", job_id=8, status=ApplicationStatus.INTERVIEW)
    rig.apply(3, source="seek")
    rig.apply(4, source="seek", status=ApplicationStatus.REJECTED)
    rig.apply(5, source="indeed_alert")

    channels = {item.channel: item for item in rig.service.overview("30d").channels}

    assert channels["direct_email"].applications == 1
    assert (channels["ats"].applications, channels["ats"].response_rate) == (1, 100.0)
    assert (channels["seek"].applications, channels["seek"].response_rate) == (2, 50.0)
    assert channels["linkedin"].applications == 0 and channels["linkedin"].response_rate is None
    assert "other" not in channels


def test_the_fit_histogram_buckets_open_jobs_and_marks_60_plus_as_worth_applying() -> None:
    rig = Rig()
    for score in (10, 45, 55, 65, 79, 85):
        rig.job(f"Role {score}", score, "seek_alert")

    buckets = {item.label: item for item in rig.service.overview("30d").fit_histogram}

    assert [item.count for item in buckets.values()] == [1, 0, 1, 1, 2, 1]
    assert buckets["60\u201379"].worth_applying and not buckets["50\u201359"].worth_applying


def test_job_sources_are_shared_out_with_companies_and_the_insight_names_the_biggest() -> None:
    rig = Rig()
    rig.job("A", 70, "greenhouse")
    rig.job("B", 70, "ashby")
    rig.job("C", 70, "seek_alert")
    rig.job("D", 70, "indeed_alert")

    overview = rig.service.overview("30d")
    shares = {item.label: item for item in overview.sources}

    assert (shares["ATS boards"].count, shares["ATS boards"].companies) == (2, 2)
    assert shares["ATS boards"].share == 50.0
    assert shares["Indeed & other"].count == 1
    assert overview.insight.startswith("ATS boards bring the most jobs: 50%")


def test_the_insight_is_calm_when_there_are_no_jobs() -> None:
    assert Rig().service.overview("30d").insight == "No jobs found in this period yet."


def test_the_analytics_endpoints_answer_for_an_empty_account(client: TestClient) -> None:
    today = client.get("/analytics/today").json()
    overview = client.get("/analytics/overview?range=7d").json()

    assert (today["applied_today"], today["response_rate"]) == (0, None)
    assert (overview["applications"], len(overview["per_day"])) == (0, 7)


def test_an_unknown_range_is_refused(client: TestClient) -> None:
    assert client.get("/analytics/overview?range=year").status_code == 422


def test_live_assessments_and_interviews_are_counted_with_the_next_due_date() -> None:
    rig = Rig()
    for days, status, due in (
        (5, ApplicationStatus.ASSESSMENT, 5),
        (6, ApplicationStatus.INTERVIEW, 9),
        (7, ApplicationStatus.ASSESSMENT, -2),
    ):
        identifier = rig.apply(days, status=status)
        due_on = (NOW + timedelta(days=due)).date()
        rig.tracker.edit_application(identifier, ApplicationEdit(due_on=due_on))
    rig.apply(8)

    stats = rig.service.today()

    assert stats.interviews_and_assessments == 3
    assert (stats.next_due_company, stats.next_due_on.isoformat()) == ("Acme", "2026-12-30")


def test_imported_applications_are_left_out_of_the_week_comparison() -> None:
    rig = Rig()
    rig.apply(1)
    rig.apply(9)
    rig.apply(10, imported=True)
    rig.apply(11, imported=True)

    stats = rig.service.today()

    assert (stats.applied_this_week, stats.applied_last_week, stats.imported_total) == (1, 1, 2)


def test_the_chart_shows_imported_applications_as_a_separate_count() -> None:
    rig = Rig()
    rig.apply(2)
    rig.apply(2, imported=True)
    rig.apply(2, imported=True)

    day = next(entry for entry in rig.service.today().per_day if entry.imported)

    assert (day.count, day.imported) == (1, 2)


def test_the_week_change_waits_for_two_full_weeks_of_live_data() -> None:
    young = Rig()
    young.apply(3)
    young.apply(12, imported=True)
    established = Rig()
    established.apply(3)
    established.apply(13)

    assert young.service.today().week_change_ready is False
    assert established.service.today().week_change_ready is True
