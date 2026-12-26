import pytest

from app.core.errors import AiUnavailableError
from app.modules.inbox import JobRecord, NewJob
from app.modules.scoring import RolePrefilter, ScoringRules
from app.modules.scoring.prefilter import KEEP, UNRELATED_ROLE, WRONG_LOCATION
from test_scoring_pipeline import build

PREFILTER = RolePrefilter()


def record(title: str, location: str = "") -> JobRecord:
    return JobRecord(
        id=1, title=title, company="Acme", url="", source="", description="", fit_score=None,
        location=location,
    )  # fmt: skip


@pytest.mark.parametrize(
    "title",
    [
        "Graduate Software Engineer",
        "Front-End Developer",
        "Full Stack Engineer",
        "AI Engineer",
        "Machine Learning Engineer",
        "DevOps Engineer",
        "IT Support Officer",
        "QA Analyst",
        "Game Programmer",
        "Data Analyst",
    ],
)
def test_software_and_it_titles_are_kept(title: str) -> None:
    assert PREFILTER.drop_reason(record(title)) == KEEP


@pytest.mark.parametrize(
    "title",
    [
        "Barista",
        "Retail Sales Assistant",
        "Mechanical Engineer",
        "Sales Engineer",
        "Forklift Driver",
        "Registered Nurse",
        "Office Cleaner",
        "Marketing Coordinator",
    ],
)
def test_unrelated_titles_are_dropped(title: str) -> None:
    assert PREFILTER.drop_reason(record(title)) == UNRELATED_ROLE


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Sydney NSW", KEEP),
        ("Parramatta, Sydney NSW", KEEP),
        ("", KEEP),
        ("Posted on 9 Dec 2026", KEEP),
        ("Remote", KEEP),
        ("Melbourne VIC", WRONG_LOCATION),
        ("Brisbane QLD", WRONG_LOCATION),
        ("Remote - Auckland", WRONG_LOCATION),
        ("Newcastle, NSW", KEEP),
    ],
)
def test_only_jobs_that_name_another_place_are_dropped(location: str, expected: str) -> None:
    assert PREFILTER.drop_reason(record("Software Engineer", location)) == expected


def rules(**changes: object) -> ScoringRules:
    return ScoringRules(threshold=60, batch_limit=50, **changes)


def test_unwanted_jobs_never_reach_the_model_and_are_counted() -> None:
    service, inbox, scorer = build()
    inbox.add_job(NewJob(title="Python Software Engineer", company="Acme", location="Sydney NSW"))
    inbox.add_job(NewJob(title="Python Barista", company="Cafe"))
    inbox.add_job(NewJob(title="Python Software Engineer", company="Beta", location="Perth WA"))

    report = service.score_new(rules())

    assert (report.scored, report.unrelated_role, report.wrong_location) == (1, 1, 1)
    assert len(scorer.job_texts) == 1


def test_jobs_already_applied_to_are_skipped() -> None:
    service, inbox, scorer = build()
    applied = inbox.add_job(NewJob(title="Python Software Engineer", company="Acme"))

    report = service.score_new(rules(skip_job_ids=[applied.id]))

    assert (report.already_applied, report.scored, scorer.job_texts) == (1, 0, [])


def test_senior_roles_are_capped_without_a_model_call() -> None:
    service, inbox, scorer = build()
    senior = inbox.add_job(NewJob(title="Senior Python Software Engineer", company="Acme"))

    report = service.score_new(rules())

    assert (report.capped_by_seniority, report.scored, scorer.job_texts) == (1, 0, [])
    assert inbox.get_job(senior.id).fit_score == 30


def test_the_newest_jobs_are_scored_first() -> None:
    service, inbox, scorer = build()
    for company in ("First", "Second", "Third"):
        inbox.add_job(NewJob(title="Python Software Engineer", company=company))

    service.score_new(ScoringRules(threshold=60, batch_limit=2))

    assert [text.split("\n")[1] for text in scorer.job_texts] == [
        "Company: Third",
        "Company: Second",
    ]


def test_seniority_capped_jobs_do_not_use_up_the_batch_limit() -> None:
    service, inbox, scorer = build()
    inbox.add_job(NewJob(title="Python Software Engineer", company="Old"))
    for number in range(3):
        inbox.add_job(NewJob(title=f"Senior Python Engineer {number}", company="Acme"))

    service.score_new(ScoringRules(threshold=60, batch_limit=1))

    assert len(scorer.job_texts) == 1


def test_a_model_that_keeps_failing_stops_the_run() -> None:
    service, inbox, _ = build()

    class DownScorer:
        def score(self, profile_text: str, job_text: str):
            raise AiUnavailableError("model is down")

    service._scorer = DownScorer()
    for number in range(8):
        inbox.add_job(NewJob(title=f"Python Software Engineer {number}", company="Acme"))

    report = service.score_new(rules())

    assert (report.failed, report.stopped_early) == (5, True)


def test_expired_jobs_are_not_scored() -> None:
    service, inbox, scorer = build()
    inbox.add_job(NewJob(title="Python Software Engineer", company="Acme", url="https://x/1"))
    inbox.mark_expired("https://x/1")

    report = service.score_new(rules())

    assert (report.scored, scorer.job_texts) == (0, [])


def test_a_stub_ad_is_scored_on_title_and_company_and_flagged_for_pasting() -> None:
    service, inbox, scorer = build()
    stub = inbox.add_job(NewJob(title="Network Systems Engineer", company="Compnow"))

    report = service.score_new(rules())

    assert (report.scored, report.scored_on_title_only, report.not_relevant) == (1, 1, 0)
    assert "Company: Compnow" in scorer.job_texts[0]
    assert inbox.get_job(stub.id).thin_ad


def test_a_full_ad_with_no_overlap_with_the_profile_is_still_dropped() -> None:
    service, inbox, scorer = build()
    full_ad = "plumbing and pipes " * 40
    inbox.add_job(NewJob(title="Network Technician", company="Compnow", description=full_ad))

    report = service.score_new(rules())

    assert (report.not_relevant, report.scored, scorer.job_texts) == (1, 0, [])
