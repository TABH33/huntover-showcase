from datetime import UTC, datetime
from typing import Any

import pytest

from app.db.models import ApplicationStatus
from app.modules.applied import AppliedJobsService, AppliedRules
from app.modules.applied.matcher import has_similar_title, is_same_company, listing_id
from app.modules.inbox import JobRecord
from app.modules.tracker import NewApplication, TrackerService
from fakes import InMemoryApplicationRepository

TODAY = datetime(2026, 12, 23, tzinfo=UTC)
RECENT = datetime(2026, 12, 14, tzinfo=UTC)
OLD = datetime(2026, 10, 1, tzinfo=UTC)


def build_service() -> tuple[AppliedJobsService, TrackerService]:
    tracker = TrackerService(InMemoryApplicationRepository())
    return AppliedJobsService(tracker, AppliedRules(30), lambda: TODAY), tracker


def apply_to(tracker: TrackerService, company: str, title: str, **changes: Any) -> None:
    fields = {"status": ApplicationStatus.APPLIED, "applied_at": RECENT, **changes}
    tracker.record_application(NewApplication(title=title, company=company, **fields))


def job(title: str, company: str, **changes: Any) -> JobRecord:
    fields = {"id": 500, "url": "", "source": "", "description": "", "fit_score": 90, **changes}
    return JobRecord(title=title, company=company, **fields)


def test_a_job_for_the_same_listing_is_already_applied() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Engineer", url="https://www.seek.com.au/job/9001?ref=x")

    [shown] = service.annotate(
        [job("Totally Different", "Other", url="https://seek.com.au/job/9001")]
    )

    assert shown.application is not None and shown.application.same_role


def test_same_company_and_similar_title_is_already_applied_with_date_and_status() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Finlyn IT Professional Services", "Graduate/ Junior Software Engineer")

    [shown] = service.annotate([job("Graduate/Junior Software Engineer (Sydney)", "Finlyn")])

    assert shown.application is not None
    assert shown.application.summary == "applied on 2026-12-14 (applied)"


def test_already_applied_jobs_are_not_recommended() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer")

    kept = service.recommendable(
        [job("Backend Engineer", "Acme"), job("Backend Engineer", "Beta", id=501)]
    )

    assert [item.company for item in kept] == ["Beta"]


def test_a_different_role_at_a_company_applied_to_recently_is_kept_with_a_badge() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer")

    [kept] = service.recommendable([job("Data Analyst", "Acme")])

    assert kept.application is not None
    assert kept.application.summary == "Already applied to this company"
    assert not kept.application.same_role


def test_a_different_role_at_a_company_applied_to_long_ago_has_no_badge() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer", applied_at=OLD)

    [kept] = service.recommendable([job("Data Analyst", "Acme")])

    assert kept.application is None


def test_an_application_still_needing_action_does_not_count_as_applied() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer", status=ApplicationStatus.NEEDS_ACTION)

    [kept] = service.recommendable([job("Backend Engineer", "Acme")])

    assert kept.application is None


def test_an_unrelated_company_is_untouched() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer")

    [kept] = service.recommendable([job("Backend Engineer", "Zeta")])

    assert kept.application is None


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("Finlyn", "Finlyn IT Professional Services", True),
        ("Acme Pty Ltd", "Acme", True),
        ("Zentra", "Zentry Co", False),
        ("Ab", "Abc", False),
    ],
)
def test_company_names_match_by_prefix_ignoring_suffixes(
    first: str, second: str, expected: bool
) -> None:
    assert is_same_company(first, second) is expected


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        ("Graduate Software Engineer", "Graduate Software Engineer (Sydney)", True),
        ("Software Engineer", "Software Engineers", True),
        ("Graduate Software Engineer", "Head of Finance", False),
    ],
)
def test_titles_match_fuzzily(first: str, second: str, expected: bool) -> None:
    assert has_similar_title(first, second) is expected


def test_listing_id_reads_the_seek_job_number() -> None:
    assert listing_id("https://www.seek.com.au/job/96459486?type=standard") == "96459486"


@pytest.mark.parametrize(
    "status",
    [
        ApplicationStatus.APPLIED,
        ApplicationStatus.WAITING,
        ApplicationStatus.WITHDRAWN,
        ApplicationStatus.CLOSED,
        ApplicationStatus.REJECTED,
        ApplicationStatus.INTERVIEW,
    ],
)
def test_a_job_with_an_application_in_any_stage_is_not_a_top_match(status) -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer", status=status)

    assert service.recommendable([job("Backend Engineer", "Acme")]) == []


def test_a_job_still_waiting_in_the_action_center_stays_a_top_match() -> None:
    service, tracker = build_service()
    apply_to(tracker, "Acme", "Backend Engineer", status=ApplicationStatus.NEEDS_ACTION)

    assert len(service.recommendable([job("Backend Engineer", "Acme")])) == 1


def test_a_job_whose_ad_closing_date_has_passed_is_not_a_top_match() -> None:
    service, _ = build_service()
    closed = job("Data Analyst", "Acme", description="Applications close on 10 December 2026.")
    open_ad = job(
        "Data Analyst", "Beta", id=501, description="Applications close 30 December 2026."
    )

    kept = service.recommendable([closed, open_ad])

    assert [item.company for item in kept] == ["Beta"]
