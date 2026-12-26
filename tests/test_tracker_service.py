from datetime import UTC, datetime

import pytest

from app.core.errors import ApplicationNotFoundError
from app.db.models import ApplicationStatus, ChangeSource
from app.modules.tracker import ApplicationEdit, NewApplication, StatusUpdate, TrackerService
from fakes import InMemoryApplicationRepository


def manual(status: ApplicationStatus, note: str = "") -> StatusUpdate:
    return StatusUpdate(status=status, source=ChangeSource.MANUAL, note=note)


def build_new_application(**overrides: object) -> NewApplication:
    fields = {"title": "Backend Engineer", "company": "Example Pty", **overrides}
    return NewApplication(**fields)


def test_recorded_application_can_be_read_back() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    recorded = service.record_application(build_new_application())

    assert service.get_application(recorded.id).company == "Example Pty"


def test_title_and_company_can_be_edited() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    recorded = service.record_application(build_new_application())

    service.edit_application(recorded.id, ApplicationEdit(title="Lead", company="Globex"))

    edited = service.get_application(recorded.id)
    assert (edited.title, edited.company) == ("Lead", "Globex")


def test_applications_with_employer_activity_are_listed_first() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    service.record_application(build_new_application(company="First"))
    second = service.record_application(build_new_application(company="Second"))

    service.edit_application(
        second.id, ApplicationEdit(employer_activity_at=datetime(2026, 12, 16, tzinfo=UTC))
    )

    assert [item.company for item in service.list_applications(None)] == ["Second", "First"]


def test_unknown_application_is_reported() -> None:
    service = TrackerService(InMemoryApplicationRepository())

    with pytest.raises(ApplicationNotFoundError):
        service.get_application(99)


def test_list_without_status_returns_every_application() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    service.record_application(build_new_application())
    service.record_application(build_new_application(status=ApplicationStatus.APPLIED))

    assert len(service.list_applications(None)) == 2


def test_list_with_status_returns_only_matching_applications() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    service.record_application(build_new_application())
    service.record_application(build_new_application(status=ApplicationStatus.APPLIED))

    applied = service.list_applications(ApplicationStatus.APPLIED)

    assert [item.status for item in applied] == [ApplicationStatus.APPLIED]


def test_change_status_updates_the_application() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    recorded = service.record_application(build_new_application())

    service.change_status(recorded.id, manual(ApplicationStatus.INTERVIEW))

    assert service.get_application(recorded.id).status == ApplicationStatus.INTERVIEW


def test_change_status_of_unknown_application_is_reported() -> None:
    service = TrackerService(InMemoryApplicationRepository())

    with pytest.raises(ApplicationNotFoundError):
        service.change_status(99, manual(ApplicationStatus.CLOSED))


def test_every_status_change_is_kept_in_the_history() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    recorded = service.record_application(build_new_application())
    service.change_status(recorded.id, manual(ApplicationStatus.APPLIED))
    service.change_status(recorded.id, manual(ApplicationStatus.REJECTED, "No fit"))

    history = service.list_history(recorded.id)

    assert [event.to_status for event in history] == ["needs_action", "applied", "rejected"]
    assert history[2].from_status == "applied"
    assert history[2].note == "No fit"


def test_editing_changes_only_the_given_fields() -> None:
    service = TrackerService(InMemoryApplicationRepository())
    recorded = service.record_application(build_new_application(next_step="Send CV"))

    service.edit_application(recorded.id, ApplicationEdit(contact_email="jobs@example.com"))

    edited = service.get_application(recorded.id)
    assert (edited.contact_email, edited.next_step) == ("jobs@example.com", "Send CV")
