from sqlmodel import Session

from app.db.models import ProfileData
from app.modules.inbox import InboxService, NewJob, SqlJobRepository
from app.modules.profile import ProfileService, SqlProfileRepository
from app.modules.tracker import NewApplication, SqlApplicationRepository, TrackerService


def test_a_user_cannot_see_another_users_jobs(session: Session) -> None:
    InboxService(SqlJobRepository(session, user_id=1)).add_job(NewJob(title="A", company="X"))
    other = InboxService(SqlJobRepository(session, user_id=2))

    assert other.list_jobs() == []
    assert other.add_job(NewJob(title="A", company="X")).title == "A"


def test_each_user_has_their_own_profile(session: Session) -> None:
    ProfileService(SqlProfileRepository(session, 1)).save_profile(
        ProfileData(full_name="Ada Example", email="ada@example.com")
    )
    ProfileService(SqlProfileRepository(session, 2)).save_profile(
        ProfileData(full_name="Grace Sample", email="grace@example.com")
    )

    assert ProfileService(SqlProfileRepository(session, 1)).get_profile().full_name == "Ada Example"
    assert (
        ProfileService(SqlProfileRepository(session, 2)).get_profile().full_name == "Grace Sample"
    )


def test_applications_are_scoped_to_their_owner(session: Session) -> None:
    TrackerService(SqlApplicationRepository(session, 1)).record_application(
        NewApplication(title="Dev", company="Example Studio")
    )

    assert TrackerService(SqlApplicationRepository(session, 2)).list_applications(None) == []
