import pytest

from app.core.seniority import MID_SCORE_CEILING, Seniority, judge_seniority
from app.db.models import ProfileData
from app.modules.inbox import FitDetails, InboxService, JobRecord, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringRules, ScoringService
from app.modules.scoring.adjustment import adjust_fit, match_family, with_adjustments
from fakes import FakeFitScorer, InMemoryJobRepository, InMemoryProfileRepository

FULL_AD = "Build and run services in Python for our customers. " * 12
RULES = ScoringRules(threshold=60, batch_limit=10)


def record(title: str, description: str = FULL_AD, **changes: object) -> JobRecord:
    fields = {"id": 1, "company": "Acme", "url": "", "source": "", "fit_score": None, **changes}
    return JobRecord(title=title, description=description, **fields)


def score_of(title: str, model_score: int = 90, description: str = FULL_AD) -> int:
    return adjust_fit(record(title, description), model_score, RULES).score


@pytest.mark.parametrize(
    ("title", "weight"),
    [
        ("Graduate Software Engineer", 1.0),
        ("Machine Learning Engineer", 1.0),
        ("Game Programmer", 1.0),
        ("Analyst Programmer", 1.0),
        ("Service Desk Analyst", 0.6),
        ("EUC Engineer", 0.6),
        ("Customer Technical Support Consultant", 0.3),
        ("Customer Support Engineer", 0.3),
        ("Software Engineer, Customer Platform", 1.0),
    ],
)
def test_role_families_weight_the_score(title: str, weight: float) -> None:
    assert score_of(title) == round(90 * weight)


def test_a_role_in_no_listed_family_counts_like_it_support() -> None:
    assert match_family("Cloud Architect", RULES.role_families) is None
    assert score_of("Cloud Architect") == round(90 * RULES.unlisted_role_weight)


def test_a_title_only_score_never_passes_seventy() -> None:
    assert score_of("Software Engineer", 100, description="") == 70


def test_a_full_ad_score_is_not_capped() -> None:
    assert score_of("Software Engineer", 100) == 100


@pytest.mark.parametrize(
    "title", ["Level 2/3 System Engineer", "L2/L3 Support Engineer", "Level 3 Analyst"]
)
def test_support_levels_two_and_three_are_mid_level(title: str) -> None:
    assert judge_seniority(title, "").level is Seniority.MID
    assert score_of(title, 100) <= MID_SCORE_CEILING


@pytest.mark.parametrize(
    "title", ["Level 1 Service Desk", "L1 Support Analyst", "IT Support (Level 1/2)"]
)
def test_level_one_is_junior(title: str) -> None:
    assert judge_seniority(title, "").level is Seniority.JUNIOR


def test_snr_means_senior() -> None:
    assert judge_seniority("Snr Software Engineer", "").level is Seniority.SENIOR


@pytest.mark.parametrize(
    "title", ["Game Development Officer", "Sports Development Officer", "Coach Software"]
)
def test_sporting_development_roles_score_zero(title: str) -> None:
    assert score_of(title, 95) == 0


def build() -> tuple[ScoringService, InboxService]:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada", email="a@example.com", skills=["python"]))
    inbox = InboxService(InMemoryJobRepository())
    return ScoringService(profiles, inbox, FakeFitScorer()), inbox


def test_rerank_adjusts_stored_scores_without_the_model_and_is_repeatable() -> None:
    service, inbox = build()
    job = inbox.add_job(NewJob(title="Service Desk Analyst", company="Acme", description=FULL_AD))
    inbox.record_fit(job.id, FitDetails(score=95, reasons=["fits"], missing_skills=[]))

    first = service.rerank(RULES)
    second = service.rerank(RULES)

    stored = inbox.get_job(job.id)
    assert (first, second) == (1, 0)
    assert (stored.fit_score, stored.model_score) == (57, 95)
    assert stored.fit_reasons.count("fits") == 1


def test_top_jobs_rank_by_score_then_full_ads_first() -> None:
    service, inbox = build()
    stub = inbox.add_job(NewJob(title="Software Engineer", company="Stub Co"))
    full = inbox.add_job(NewJob(title="Software Engineer", company="Full Co", description=FULL_AD))
    best = inbox.add_job(NewJob(title="Software Engineer", company="Best Co", description=FULL_AD))
    for job, score in ((stub, 70), (full, 70), (best, 88)):
        inbox.record_fit(job.id, FitDetails(score=score, reasons=[], missing_skills=[]))

    ranked = [job.company for job in service.qualified_jobs(60)]

    assert ranked == ["Best Co", "Full Co", "Stub Co"]


def test_adjustment_notes_replace_older_ones() -> None:
    adjusted = adjust_fit(record("Software Engineer", ""), 100, RULES)
    first = with_adjustments(["fits", "Seniority: old note"], adjusted)

    assert first == [
        "fits",
        "Score adjusted: title and company only, capped at 70 until the ad is pasted",
    ]


def test_equal_scores_fall_back_to_the_model_score() -> None:
    service, inbox = build()
    weaker = inbox.add_job(NewJob(title="Software Engineer", company="Weak Co"))
    stronger = inbox.add_job(NewJob(title="Software Engineer", company="Strong Co"))
    inbox.record_fit(weaker.id, FitDetails(score=70, reasons=[], missing_skills=[], model_score=80))
    inbox.record_fit(
        stronger.id, FitDetails(score=70, reasons=[], missing_skills=[], model_score=95)
    )

    ranked = [job.company for job in service.qualified_jobs(60)]

    assert ranked == ["Strong Co", "Weak Co"]
