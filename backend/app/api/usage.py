from dataclasses import replace
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends
from sqlmodel import SQLModel

from app.adapters.web_search import TavilySearch
from app.api.ai_dependencies import provide_usage_guard
from app.api.identity import CurrentUserId, SessionDependency
from app.core.config import load_settings
from app.core.errors import WebSearchError
from app.db.models import current_time
from app.modules.ai import UsageGuard, UsageSummary
from app.modules.documents import LetterRunRecord, SqlLetterRunLog
from app.modules.resolver.search_budget import SqlSearchStore

SEARCH_TIMEOUT_SECONDS = 15


class SearchCredits(SQLModel):
    configured: bool
    used: int | None = None
    limit: int | None = None
    searches_today: int = 0
    daily_cap: int = 0


router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("")
def read_usage(guard: Annotated[UsageGuard, Depends(provide_usage_guard)]) -> UsageSummary:
    mode = load_settings().premium_provider.value
    return replace(guard.summarize(), premium_mode=mode)


@router.get("/letters")
def read_last_letter_run(
    session: SessionDependency, user_id: CurrentUserId
) -> LetterRunRecord | None:
    return SqlLetterRunLog(session, user_id).last()


@router.get("/search")
def read_search_credits(session: SessionDependency, user_id: CurrentUserId) -> SearchCredits:
    settings = load_settings()
    if not settings.tavily_api_key:
        return SearchCredits(configured=False, daily_cap=settings.search_queries_per_day)
    today = current_time().replace(hour=0, minute=0, second=0, microsecond=0)
    credits = SearchCredits(
        configured=True,
        searches_today=SqlSearchStore(session, user_id).count_since(today),
        daily_cap=settings.search_queries_per_day,
    )
    try:
        reading = TavilySearch(
            httpx.Client(timeout=SEARCH_TIMEOUT_SECONDS), settings.tavily_api_key
        )
        used = reading.credits()
    except WebSearchError:
        return credits
    return credits.model_copy(update={"used": used.used, "limit": used.limit})
