from app.core.ai import ProviderTier, TaskType
from app.modules.ai import ModelRouter
from fakes import FakeLLMProvider

LOCAL = FakeLLMProvider(name="local")
PREMIUM = FakeLLMProvider(name="premium", tier=ProviderTier.PREMIUM)


def test_bulk_tasks_stay_on_the_local_model_even_with_a_premium_provider() -> None:
    router = ModelRouter(LOCAL, PREMIUM, {})

    assert router.choose(TaskType.FIT_SCORING_FIRST_PASS) is LOCAL
    assert router.choose(TaskType.EMAIL_CLASSIFICATION) is LOCAL


def test_quality_tasks_use_the_premium_provider_when_configured() -> None:
    router = ModelRouter(LOCAL, PREMIUM, {})

    assert router.choose(TaskType.COVER_LETTER) is PREMIUM
    assert router.choose(TaskType.FINAL_REVIEW) is PREMIUM


def test_bulk_extraction_tasks_use_the_fast_local_model() -> None:
    fast = FakeLLMProvider(name="fast")
    router = ModelRouter(LOCAL, PREMIUM, {}).with_fast_local(fast)

    assert router.choose(TaskType.EMAIL_CLASSIFICATION) is fast
    assert router.choose(TaskType.DEDUPLICATION) is fast
    assert router.choose(TaskType.JOB_PARSING) is fast


def test_scoring_and_research_stay_on_the_standard_local_model() -> None:
    fast = FakeLLMProvider(name="fast")
    router = ModelRouter(LOCAL, PREMIUM, {}).with_fast_local(fast)

    assert router.choose(TaskType.FIT_SCORING_FIRST_PASS) is LOCAL
    assert router.choose(TaskType.DEEP_RESEARCH) is LOCAL


def test_everything_runs_locally_without_a_premium_provider() -> None:
    router = ModelRouter(LOCAL, None, {})

    assert all(router.choose(task) is LOCAL for task in TaskType)


def test_configured_rules_override_the_defaults() -> None:
    router = ModelRouter(LOCAL, PREMIUM, {TaskType.COVER_LETTER: ProviderTier.LOCAL})

    assert router.choose(TaskType.COVER_LETTER) is LOCAL


def test_writing_tasks_fall_back_to_the_local_writing_model():
    writing = FakeLLMProvider(name="writing")
    router = ModelRouter(LOCAL, None, {}).with_writing_local(writing)

    assert router.choose(TaskType.COVER_LETTER) is writing
    assert router.choose(TaskType.FIT_SCORING_FIRST_PASS) is LOCAL
