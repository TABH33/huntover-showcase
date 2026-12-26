import pytest

from app.db.models import ProfileData
from app.modules.profile import ProfileService
from app.modules.screeners import ScreenerService
from fakes import InMemoryProfileRepository


def build_service(**facts) -> ScreenerService:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada Example", email="ada@example.com", **facts))
    return ScreenerService(profiles)


OWNER_FACTS = {
    "has_full_work_rights": True,
    "is_citizen_or_resident": False,
    "sponsorship_answer": "No sponsorship needed for at least 2 years (visa valid to 2028)",
}


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Do you have full work rights in Australia?", "Yes"),
        ("Are you legally entitled to work in Australia?", "Yes"),
        ("Are you an Australian citizen/permanent resident?", "No"),
        (
            "Will you now or in the future require visa sponsorship?",
            "No sponsorship needed for at least 2 years (visa valid to 2028)",
        ),
    ],
)
def test_work_rights_questions_are_answered_from_the_profile(question, expected) -> None:
    answer = build_service(**OWNER_FACTS).answer(question)

    assert (answer.answer, answer.answered, answer.needs_review) == (expected, True, False)


@pytest.mark.parametrize(
    "question",
    [
        "Which visa subclass do you hold and when does it expire?",
        "Are you a citizen, or do you require sponsorship?",
    ],
)
def test_other_visa_and_mixed_questions_are_flagged_for_review(question) -> None:
    answer = build_service(**OWNER_FACTS).answer(question)

    assert (answer.answered, answer.needs_review) == (False, True)


def test_a_profile_without_the_fact_is_flagged_instead_of_guessed() -> None:
    answer = build_service().answer("Do you have full work rights in Australia?")

    assert (answer.answer, answer.needs_review) == ("", True)


def test_an_unrelated_question_is_left_alone() -> None:
    answer = build_service(**OWNER_FACTS).answer("What is your favourite programming language?")

    assert (answer.answered, answer.needs_review) == (False, False)
