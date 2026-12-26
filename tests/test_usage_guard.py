from datetime import UTC, datetime, timedelta

from app.adapters.llm_provider import TokenUsage
from app.core.ai import TaskType
from app.modules.ai import TokenPrice, UsageCaps, UsageGuard, UsagePolicy
from fakes import InMemoryUsageRepository

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=UTC)
CALL = TokenUsage(input_tokens=1000, output_tokens=500)


def build_guard(**cap_overrides: float) -> UsageGuard:
    caps = {
        "premium_calls_per_day": 20,
        "premium_tokens_per_day": 100_000,
        "monthly_budget_aud": 10.0,
        **cap_overrides,
    }
    policy = UsagePolicy(UsageCaps(**caps), TokenPrice(4.5, 22.5), timedelta(hours=5))
    return UsageGuard(InMemoryUsageRepository(lambda: NOW), policy, lambda: NOW)


def record_calls(guard: UsageGuard, count: int, usage: TokenUsage = CALL) -> None:
    for _ in range(count):
        guard.record_premium_call("claude", TaskType.COVER_LETTER, usage)


def test_premium_is_allowed_before_any_usage() -> None:
    assert build_guard().check_premium_allowed().allowed


def test_daily_call_cap_blocks_the_next_call() -> None:
    guard = build_guard(premium_calls_per_day=2)
    record_calls(guard, 2)

    verdict = guard.check_premium_allowed()

    assert not verdict.allowed
    assert "call cap" in verdict.reason


def test_daily_token_cap_blocks_the_next_call() -> None:
    guard = build_guard(premium_tokens_per_day=1000)
    record_calls(guard, 1)

    assert "token cap" in guard.check_premium_allowed().reason


def test_cache_reads_do_not_count_against_the_token_cap() -> None:
    guard = build_guard(premium_tokens_per_day=2000)
    usage = TokenUsage(input_tokens=1000, output_tokens=500, cache_read_tokens=60_000)
    record_calls(guard, 1, usage)

    assert guard.check_premium_allowed().allowed


def test_monthly_budget_blocks_the_next_call() -> None:
    guard = build_guard(monthly_budget_aud=0.01)
    record_calls(guard, 1, TokenUsage(input_tokens=10_000, output_tokens=10_000))

    assert "budget" in guard.check_premium_allowed().reason


def test_call_cost_comes_from_the_token_price() -> None:
    guard = build_guard()
    record_calls(guard, 1, TokenUsage(input_tokens=1_000_000, output_tokens=1_000_000))

    assert guard.summarize().today.cost_aud == 27.0


def test_pause_blocks_premium_until_the_resume_time() -> None:
    guard = build_guard()

    resume_at = guard.pause_premium(None)

    assert resume_at == NOW + timedelta(hours=5)
    assert "paused" in guard.check_premium_allowed().reason


def test_pause_uses_the_providers_retry_time_when_given() -> None:
    guard = build_guard()
    retry_after = NOW + timedelta(minutes=30)

    assert guard.pause_premium(retry_after) == retry_after


def test_expired_pause_no_longer_blocks_premium() -> None:
    guard = build_guard()
    guard.pause_premium(NOW - timedelta(minutes=1))

    assert guard.check_premium_allowed().allowed


def test_a_call_cap_reports_when_the_oldest_call_ages_out() -> None:
    guard = build_guard(premium_calls_per_day=2)
    record_calls(guard, 2)

    summary = guard.summarize()

    assert summary.resumes_at == NOW + timedelta(days=1)


def test_no_resume_time_is_reported_while_under_the_caps() -> None:
    guard = build_guard()
    record_calls(guard, 1)

    assert guard.summarize().resumes_at is None


def test_a_token_cap_resumes_when_enough_tokens_age_out() -> None:
    guard = build_guard(premium_tokens_per_day=2000)
    record_calls(guard, 2)

    assert guard.summarize().resumes_at == NOW + timedelta(days=1)
