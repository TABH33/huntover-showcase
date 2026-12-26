import pytest

from app.core.required_stack import judge_required_stack
from app.db.models import ProfileData
from app.modules.inbox import FitDetails, InboxService, NewJob
from app.modules.profile import ProfileService
from app.modules.scoring import ScoringService
from app.modules.scoring.schemas import ScoringRules
from fakes import FakeFitScorer, InMemoryJobRepository, InMemoryProfileRepository

JAVA_AD = """About the role
We build networks with Java and Kotlin.
Requirements
- Experience with Java/Kotlin
- Strong experience with Spring Boot
Nice to have
- Python, Go
""" + ("We value clear writing and steady delivery. " * 10)
PYTHON_AD = "Requirements: strong Python and FastAPI. Nice to have: Rust, Go. " + (
    "We ship small changes often. " * 10
)
PROFILE_SKILLS = ["Python", "FastAPI", "React", "SQL"]
PROFILE_TEXT = " ".join(PROFILE_SKILLS)


def test_a_missing_primary_language_caps_the_score_at_75() -> None:
    verdict = judge_required_stack(JAVA_AD, PROFILE_TEXT)

    assert verdict is not None
    assert verdict.cap == 75
    assert "Java/Kotlin" in verdict.note


def test_a_stack_stated_as_the_codebase_counts_as_required() -> None:
    ad = (
        "Our main codebase is a mixture of Java and Kotlin using the Spring Boot framework. "
        "You don't need Kotlin on day one. " + "We value clear writing. " * 10
    )

    verdict = judge_required_stack(ad, PROFILE_TEXT)

    assert verdict is not None and verdict.cap == 75
    assert "Java" in verdict.note and "Spring Boot" in verdict.note


def test_a_missing_framework_alone_caps_the_score_at_80() -> None:
    verdict = judge_required_stack("Experience with Python and Django is required.", PROFILE_TEXT)

    assert verdict is not None and verdict.cap == 80


@pytest.mark.parametrize(
    "ad",
    [
        PYTHON_AD,
        "Strong Python. Bonus: Kotlin and Spring Boot would be an advantage.",
        "We use Java internally but you will write Python.",
    ],
)
def test_nice_to_have_or_unrequired_stacks_do_not_cap(ad: str) -> None:
    assert judge_required_stack(ad, PROFILE_TEXT) is None


def scoring_service(skills: list[str]) -> tuple[ScoringService, InboxService]:
    profiles = ProfileService(InMemoryProfileRepository())
    profiles.save_profile(ProfileData(full_name="Ada", email="ada@example.com", skills=skills))
    inbox = InboxService(InMemoryJobRepository())
    return ScoringService(profiles, inbox, FakeFitScorer()), inbox


def test_scoring_caps_the_score_and_lists_the_reason() -> None:
    service, inbox = scoring_service(PROFILE_SKILLS)
    job = inbox.add_job(NewJob(title="Software Developer", company="Net Co", description=JAVA_AD))

    details = service.score_job(job.id, ScoringRules(threshold=60, batch_limit=1))

    assert details.score == 75
    assert any("required stack missing" in reason for reason in details.reasons)


def test_rerank_applies_the_cap_to_stored_scores_once() -> None:
    service, inbox = scoring_service(PROFILE_SKILLS)
    job = inbox.add_job(NewJob(title="Software Developer", company="Net Co", description=JAVA_AD))
    rules = ScoringRules(threshold=60, batch_limit=1)
    inbox.record_fit(job.id, details_with(95))

    first = service.rerank(rules)
    second = service.rerank(rules)
    stored = inbox.get_job(job.id)

    assert (first, second, stored.model_score) == (1, 0, 95)
    assert stored.fit_score == 75
    assert sum("required stack" in reason for reason in stored.fit_reasons) == 1


def details_with(score: int) -> FitDetails:
    return FitDetails(score=score, reasons=[], missing_skills=[], model_score=score)
