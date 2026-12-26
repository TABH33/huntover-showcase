import pytest

from app.core.errors import DuplicateJobError, JobNotFoundError
from app.modules.inbox import FitDetails, InboxService, NewJob
from fakes import InMemoryJobRepository


def build_new_job(**overrides: object) -> NewJob:
    fields = {"title": "Game Programmer", "company": "Example Studio", **overrides}
    return NewJob(**fields)


def test_added_job_can_be_read_back() -> None:
    service = InboxService(InMemoryJobRepository())
    added = service.add_job(build_new_job())

    assert service.get_job(added.id).title == "Game Programmer"


def test_job_with_the_same_link_is_rejected_as_duplicate() -> None:
    service = InboxService(InMemoryJobRepository())
    service.add_job(build_new_job(url="https://example.com/jobs/7"))

    with pytest.raises(DuplicateJobError):
        service.add_job(build_new_job(title="Other title", url="https://example.com/jobs/7"))


def test_job_without_link_is_duplicate_when_title_and_company_match() -> None:
    service = InboxService(InMemoryJobRepository())
    service.add_job(build_new_job())

    with pytest.raises(DuplicateJobError):
        service.add_job(build_new_job())


def test_unknown_job_is_reported() -> None:
    service = InboxService(InMemoryJobRepository())

    with pytest.raises(JobNotFoundError):
        service.get_job(99)


def test_recorded_fit_score_is_stored_on_the_job() -> None:
    service = InboxService(InMemoryJobRepository())
    added = service.add_job(build_new_job())

    service.record_fit(added.id, FitDetails(score=82, reasons=["Python"], missing_skills=[]))

    assert service.get_job(added.id).fit_score == 82
