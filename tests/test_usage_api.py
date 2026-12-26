from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.adapters.llm_provider import TokenUsage
from app.core.ai import TaskType
from app.core.config import Settings
from app.modules.ai import SqlUsageRepository, TokenPrice, UsageCaps, UsageGuard, UsagePolicy


def test_usage_endpoint_reports_safe_default_caps(client: TestClient) -> None:
    usage = client.get("/usage").json()

    assert usage["caps"]["premium_calls_per_day"] == Settings().premium_calls_per_day == 20
    assert usage["today"]["calls"] == 0
    assert usage["paused_until"] is None


def build_guard(session: Session, user_id: int) -> UsageGuard:
    policy = UsagePolicy(UsageCaps(20, 100_000, 10.0), TokenPrice(4.5, 22.5), timedelta(hours=5))
    return UsageGuard(SqlUsageRepository(session, user_id), policy)


def test_sql_usage_is_totalled_per_user_and_pause_survives_a_restart(session: Session) -> None:
    guard = build_guard(session, user_id=1)
    guard.record_premium_call("claude", TaskType.COVER_LETTER, TokenUsage(100, 50))
    resume_at = datetime.now(UTC) + timedelta(hours=2)
    guard.pause_premium(resume_at)
    guard.queue_for_premium_retry(TaskType.COVER_LETTER, "job:7")

    same_user = build_guard(session, user_id=1).summarize()
    other_user = build_guard(session, user_id=2).summarize()

    assert (same_user.today.calls, same_user.today.tokens) == (1, 150)
    assert same_user.paused_until == resume_at
    assert other_user.today.calls == 0
    assert other_user.paused_until is None


def test_cache_reads_are_stored_and_reported_but_not_counted_as_tokens(session: Session) -> None:
    guard = build_guard(session, user_id=1)
    guard.record_premium_call("claude", TaskType.COVER_LETTER, TokenUsage(100, 50, 9_000))

    today = build_guard(session, user_id=1).summarize().today

    assert (today.tokens, today.cache_read_tokens) == (150, 9_000)
