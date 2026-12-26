from datetime import timedelta

from sqlmodel import Session

from app.db.models import ApplicationStatus, current_time
from app.modules.tracker import NewApplication, SqlApplicationRepository, TrackerService
from app.modules.tracker.repository import is_backdated


def test_an_application_sent_days_before_it_was_logged_counts_as_imported() -> None:
    now = current_time()

    assert is_backdated(now - timedelta(days=8), now) is True


def test_an_application_sent_just_now_is_live() -> None:
    now = current_time()

    assert is_backdated(now - timedelta(hours=3), now) is False


def test_an_application_without_a_sent_date_is_not_imported() -> None:
    assert is_backdated(None, current_time()) is False


def test_a_stored_backdated_application_is_flagged_as_imported(session: Session) -> None:
    tracker = TrackerService(SqlApplicationRepository(session, 1))
    old = tracker.record_application(
        NewApplication(
            title="Developer",
            company="Acme",
            status=ApplicationStatus.APPLIED,
            applied_at=current_time() - timedelta(days=9),
        )
    )
    live = tracker.record_application(
        NewApplication(title="Analyst", company="Beta", status=ApplicationStatus.APPLIED)
    )

    assert (old.imported, live.imported) == (True, False)
