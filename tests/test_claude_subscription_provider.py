from types import SimpleNamespace

import pytest

from app.adapters.claude_subscription_provider import (
    LEAN_SESSION,
    AgentAnswer,
    AgentRunner,
    ClaudeSubscriptionProvider,
    _answer_from,
)
from app.adapters.llm_provider import LLMRequest
from app.api import ai_dependencies
from app.core.config import PremiumMode, Settings
from app.core.errors import AiReplyError, AiUnavailableError, UsageLimitReachedError


def provider_answering(answer: AgentAnswer) -> ClaudeSubscriptionProvider:
    runner = AgentRunner("model", ask=lambda model, instructions, prompt: answer)
    return ClaudeSubscriptionProvider(runner)


REQUEST = LLMRequest("instructions", "prompt")


def test_a_successful_answer_returns_text_and_token_usage() -> None:
    provider = provider_answering(AgentAnswer("Hello", 120, 30))

    reply = provider.complete(REQUEST)

    assert (reply.text, reply.usage.total) == ("Hello", 150)


def test_fresh_input_counts_cache_writes_and_cache_reads_are_kept_apart() -> None:
    message = SimpleNamespace(
        result="Hello",
        usage={
            "input_tokens": 2,
            "cache_creation_input_tokens": 600,
            "cache_read_input_tokens": 5000,
            "output_tokens": 40,
        },
        is_error=False,
        api_error_status=None,
        errors=None,
        stop_reason="end_turn",
    )

    answer = provider_answering(_answer_from(message)).complete(REQUEST)

    assert (answer.usage.input_tokens, answer.usage.output_tokens) == (602, 40)
    assert (answer.usage.cache_read_tokens, answer.usage.total) == (5000, 642)


def test_the_session_switches_off_everything_the_cli_loads_by_default() -> None:
    assert LEAN_SESSION["skills"] == [] and LEAN_SESSION["plugins"] == []
    assert LEAN_SESSION["strict_mcp_config"] is True
    assert LEAN_SESSION["thinking"] == {"type": "disabled"}


def test_the_runner_receives_the_model_instructions_and_prompt() -> None:
    seen: list[tuple[str, str, str]] = []

    def ask(model: str, instructions: str, prompt: str) -> AgentAnswer:
        seen.append((model, instructions, prompt))
        return AgentAnswer("ok", 1, 1)

    ClaudeSubscriptionProvider(AgentRunner("sonnet", ask=ask)).complete(REQUEST)

    assert seen == [("sonnet", "instructions", "prompt")]


@pytest.mark.parametrize(
    "answer",
    [
        AgentAnswer("", 0, 0, failed=True, status=429),
        AgentAnswer("", 0, 0, failed=True, detail="Claude usage limit reached, resets at 5pm"),
    ],
)
def test_a_usage_or_rate_limit_raises_the_limit_error_without_retrying(answer) -> None:
    calls: list[int] = []

    def ask(model: str, instructions: str, prompt: str) -> AgentAnswer:
        calls.append(1)
        return answer

    provider = ClaudeSubscriptionProvider(AgentRunner("m", ask=ask))

    with pytest.raises(UsageLimitReachedError):
        provider.complete(REQUEST)
    assert len(calls) == 1


def test_a_missing_sign_in_is_reported_with_the_sign_in_step() -> None:
    provider = provider_answering(AgentAnswer("", 0, 0, failed=True, detail="Not logged in"))

    with pytest.raises(AiUnavailableError, match="claude_login"):
        provider.complete(REQUEST)


def test_any_other_failure_is_a_reply_error() -> None:
    provider = provider_answering(AgentAnswer("", 0, 0, failed=True, detail="boom"))

    with pytest.raises(AiReplyError):
        provider.complete(REQUEST)


def test_the_subscription_is_offered_only_to_its_owner(monkeypatch) -> None:
    settings = Settings(premium_provider=PremiumMode.SUBSCRIPTION, subscription_owner_user_id=1)
    monkeypatch.setattr(ai_dependencies, "load_settings", lambda: settings)

    assert ai_dependencies.provide_premium_provider(1) is not None
    assert ai_dependencies.provide_premium_provider(2) is None
