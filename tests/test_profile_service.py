import pytest

from app.core.errors import ProfileNotFoundError
from app.db.models import ProfileData
from app.modules.profile import ProfileService
from fakes import InMemoryProfileRepository


def build_profile(**overrides: object) -> ProfileData:
    fields = {"full_name": "Ada Example", "email": "ada@example.com", **overrides}
    return ProfileData(**fields)


def test_get_profile_fails_when_nothing_was_saved() -> None:
    service = ProfileService(InMemoryProfileRepository())

    with pytest.raises(ProfileNotFoundError):
        service.get_profile()


def test_saved_profile_can_be_read_back() -> None:
    service = ProfileService(InMemoryProfileRepository())
    service.save_profile(build_profile(skills=["python"]))

    assert service.get_profile().skills == ["python"]


def test_saving_again_replaces_the_previous_profile() -> None:
    service = ProfileService(InMemoryProfileRepository())
    service.save_profile(build_profile(location="Sydney"))
    service.save_profile(build_profile(location="Melbourne"))

    assert service.get_profile().location == "Melbourne"
