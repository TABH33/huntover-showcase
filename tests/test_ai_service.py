from datetime import UTC, datetime, timedelta

import pytest
from pydantic import BaseModel

from app.core.ai import AiRequest, ProviderTier, TaskType
from app.core.errors import AiReplyError, UsageLimitReachedError
from app.modules.ai import AiService, ModelRouter, TokenPrice, UsageCaps, UsageGuard, UsagePolicy
from fakes import FakeLLMProvider, FakeNotifier, InMemoryUsageRepository

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
COVER_LETTER = AiRequest(TaskType.COVER_LETTER, "Write.", "Job text", subject="job:7")
SCORING = AiRequest(TaskType.FIT_SCORING_FIRST_PASS, "Score.", "Job text")


class Verdict(BaseModel):
    score: int


class Rig:
    def __init__(self, premium_outcomes: list[str | Exception], calls_per_day: int = 20) -> None:
        self.local = FakeLLMProvider(name="local", outcomes=["local reply"])
        self.premium = FakeLLMProvider(
            name="premium", tier=ProviderTier.PREMIUM, outcomes=premium_outcomes
        )
        caps = UsageCaps(calls_per_day, 100_000, 10.0)
        policy = UsagePolicy(caps, TokenPrice(4.5, 22.5), timedelta(hours=5))
        self.repository = InMemoryUsageRepository(lambda: NOW)
        self.guard = UsageGuard(self.repository, policy, lambda: NOW)
        self.notifier = FakeNotifier()
        router = ModelRouter(self.local, self.premium, {})
        self.service = AiService(router, self.guard, self.notifier)


def test_premium_task_is_answered_by_the_premium_provider_and_recorded() -> None:
    rig = Rig(["premium reply"])

    reply = rig.service.complete(COVER_LETTER)

    assert reply == "premium reply"
    assert rig.guard.summarize().today.calls == 1


def test_bulk_task_never_touches_the_premium_provider() -> None:
    rig = Rig(["premium reply"])

    assert rig.service.complete(SCORING) == "local reply"
    assert rig.premium.requests == []
    assert rig.guard.summarize().today.calls == 0


def test_reaching_the_daily_cap_falls_back_to_the_local_model() -> None:
    rig = Rig(["premium reply"], calls_per_day=1)
    rig.service.complete(COVER_LETTER)

    reply = rig.service.complete(COVER_LETTER)

    assert reply == "local reply"
    assert len(rig.premium.requests) == 1


def test_usage_limit_falls_back_to_local_queues_the_task_and_notifies() -> None:
    rig = Rig([UsageLimitReachedError(None)])

    reply = rig.service.complete(COVER_LETTER)

    assert reply == "local reply"
    queued = rig.repository.list_queued_tasks()
    assert [(task.task, task.subject) for task in queued] == [(TaskType.COVER_LETTER, "job:7")]
    assert "limit" in rig.notifier.messages[0]


def test_usage_limit_is_never_retried_in_a_loop() -> None:
    rig = Rig([UsageLimitReachedError(None)])

    for _ in range(5):
        rig.service.complete(COVER_LETTER)

    assert len(rig.premium.requests) == 1
    assert len(rig.notifier.messages) == 1


def test_structured_reply_is_validated_against_the_schema() -> None:
    rig = Rig([])
    rig.local = FakeLLMProvider(outcomes=['{"score": 7}'])
    rig.service = AiService(ModelRouter(rig.local, None, {}), rig.guard, rig.notifier)

    assert rig.service.complete_structured(SCORING, Verdict).score == 7


def test_invalid_structured_reply_is_retried_with_a_correction() -> None:
    rig = Rig([])
    local = FakeLLMProvider(outcomes=["not json", '{"score": 3}'])
    service = AiService(ModelRouter(local, None, {}), rig.guard, rig.notifier)

    assert service.complete_structured(SCORING, Verdict).score == 3
    assert "previous reply was not valid" in local.requests[1].prompt


def test_structured_retries_are_bounded() -> None:
    rig = Rig([])
    local = FakeLLMProvider(outcomes=["still not json"])
    service = AiService(ModelRouter(local, None, {}), rig.guard, rig.notifier)

    with pytest.raises(AiReplyError):
        service.complete_structured(SCORING, Verdict)
    assert len(local.requests) == 3
