import pytest

from app.core.seniority import (
    MID_SCORE_CEILING,
    NO_CEILING,
    SENIOR_SCORE_CEILING,
    Seniority,
    judge_seniority,
)
from app.db.models import ProfileData
from app.modules.inbox import InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringService
from fakes import FakeFitScorer, InMemoryJobRepository, InMemoryProfileRepository


@pytest.mark.parametrize(
    ("title", "level"),
    [
        ("Graduate Software Engineer", Seniority.GRADUATE),
        ("Junior Developer", Seniority.JUNIOR),
        ("Mid-Level Developer", Seniority.MID),
        ("Senior Backend Engineer", Seniority.SENIOR),
        ("Tech Lead", Seniority.LEAD),
        ("Workplace Technology Manager", Seniority.MANAGER),
        ("Principal Engineer", Seniority.PRINCIPAL),
        ("Head of Engineering", Seniority.HEAD),
        ("Software Engineer", Seniority.UNSPECIFIED),
    ],
)
def test_level_is_read_from_the_title(title: str, level: Seniority) -> None:
    assert judge_seniority(title, "").level is level


def test_junior_marker_wins_over_a_senior_word_in_the_title() -> None:
    assert judge_seniority("Junior Developer, Senior Team", "").level is Seniority.JUNIOR


@pytest.mark.parametrize(
    ("title", "ceiling"),
    [
        ("Graduate Engineer", NO_CEILING),
        ("Software Engineer", NO_CEILING),
        ("Mid Developer", MID_SCORE_CEILING),
        ("Senior Developer", SENIOR_SCORE_CEILING),
        ("Engineering Manager", SENIOR_SCORE_CEILING),
        ("Head of Product", SENIOR_SCORE_CEILING),
    ],
)
def test_ceiling_follows_the_level(title: str, ceiling: int) -> None:
    assert judge_seniority(title, "").ceiling == ceiling


def test_ad_welcoming_graduates_lifts_the_ceiling() -> None:
    ad = "Great team. Graduates are welcome to apply."

    assert judge_seniority("Senior Analyst", ad).ceiling == NO_CEILING


def test_ad_mentioning_graduates_without_welcoming_them_keeps_the_ceiling() -> None:
    ad = "You will mentor our graduate cohort and review pull requests."

    assert judge_seniority("Senior Analyst", ad).ceiling == SENIOR_SCORE_CEILING


def test_years_of_experience_in_the_ad_set_the_level_when_the_title_is_plain() -> None:
    verdict = judge_seniority("Software Engineer", "You bring 5+ years of experience in Python.")

    assert verdict.level is Seniority.SENIOR
    assert verdict.ceiling == SENIOR_SCORE_CEILING


def test_three_years_in_the_ad_means_mid_level() -> None:
    verdict = judge_seniority("Software Engineer", "At least 3 years' experience with APIs.")

    assert verdict.ceiling == MID_SCORE_CEILING


def build_service() -> tuple[ScoringService, InboxService]:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada", email="ada@example.com", skills=["python"]))
    inbox = InboxService(InMemoryJobRepository())
    return ScoringService(profiles, inbox, FakeFitScorer()), inbox


def test_scoring_a_senior_role_caps_the_score_and_says_why() -> None:
    service, inbox = build_service()
    job = inbox.add_job(NewJob(title="Senior Engineer", company="Example Studio"))

    service.score_job(job.id)

    stored = inbox.get_job(job.id)
    assert stored.fit_score == SENIOR_SCORE_CEILING
    assert any("seniority" in reason for reason in stored.fit_reasons)


def test_scoring_a_graduate_role_keeps_the_model_score() -> None:
    service, inbox = build_service()
    ad = "Graduate engineers build services. " * 20
    job = inbox.add_job(NewJob(title="Graduate Engineer", company="Example Studio", description=ad))

    service.score_job(job.id)

    assert inbox.get_job(job.id).fit_score == 82
