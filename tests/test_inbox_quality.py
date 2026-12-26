import pytest

from app.adapters.email_categories import JobListing
from app.core.job_text import extract_salary, normalise_location
from app.modules.email_watcher import InboxJobDiscovery
from app.modules.inbox import InboxService, NewJob
from fakes import InMemoryJobRepository


def build_inbox() -> tuple[InboxService, InMemoryJobRepository]:
    repository = InMemoryJobRepository()
    return InboxService(repository), repository


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("$84,999 per year", "$84,999 per year"),
        ("$75,000 \u2013 $85,000 per year", "$75,000 \u2013 $85,000 per year"),
        ("AUD 100000 per annum", "AUD 100000 per annum"),
        ("Sydney NSW", ""),
    ],
)
def test_salary_is_read_when_shown(line: str, expected: str) -> None:
    assert extract_salary([line]) == expected


def test_location_is_tidied() -> None:
    assert normalise_location("  Sydney   NSW, Australia ") == "Sydney NSW"


def test_the_same_job_from_another_source_is_a_duplicate() -> None:
    inbox, _ = build_inbox()
    inbox.add_job(NewJob(title="Backend Engineer", company="Acme Pty Ltd", url="https://a/1"))

    assert inbox.is_known(NewJob(title=" backend  engineer", company="ACME", url="https://b/9"))


def test_new_jobs_are_stored_normalised() -> None:
    inbox, _ = build_inbox()

    job = inbox.add_job(
        NewJob(title="  Dev  |", company="Acme. ", location="Sydney NSW, Australia")
    )

    assert (job.title, job.company, job.location) == ("Dev", "Acme", "Sydney NSW")


def test_cleaning_hides_duplicates_but_keeps_the_tracked_one() -> None:
    inbox, repository = build_inbox()
    first = repository.create(NewJob(title="Dev", company="Acme", url="https://a/1"))
    second = repository.create(NewJob(title="Dev", company="Acme Pty Ltd", url="https://a/2"))
    repository.create(NewJob(title="Other", company="Acme"))
    repository.tracked = frozenset({second.id})

    report = inbox.clean()

    assert report.duplicates == 1
    hidden = [job for job in inbox.list_jobs(include_excluded=True) if job.excluded]
    assert [(job.id, job.excluded_reason) for job in hidden] == [
        (first.id, f"duplicate of job {second.id}")
    ]


def test_cleaning_moves_the_old_description_place_into_location() -> None:
    inbox, repository = build_inbox()
    job = repository.create(
        NewJob(title="Dev", company="Acme", source="seek_alert", description="Sydney NSW")
    )

    inbox.clean()

    assert inbox.get_job(job.id).location == "Sydney NSW"


def test_a_closed_notice_hides_the_job_with_that_link() -> None:
    inbox, _ = build_inbox()
    job = inbox.add_job(NewJob(title="Dev", company="Acme", url="https://a/1"))

    assert inbox.mark_expired("https://a/1") == 1

    hidden = inbox.get_job(job.id)
    assert (hidden.excluded, hidden.excluded_reason) == (True, "expired")


def test_alert_listing_salary_and_location_reach_the_job() -> None:
    inbox, _ = build_inbox()
    listing = JobListing(
        title="Dev", company="Acme", location="Sydney NSW", salary="$90,000 per year", url="u"
    )

    InboxJobDiscovery(inbox).discover([listing], "seek_alert")

    job = inbox.list_jobs()[0]
    assert (job.location, job.salary) == ("Sydney NSW", "$90,000 per year")
