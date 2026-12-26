import httpx
from sqlmodel import Session

from app.adapters.employer_pages import PageFetcher, PoliteFetcher
from app.adapters.rendered_pages import ChromiumRenderer, NoPageFetcher, RenderedPageFetcher
from app.adapters.web_search import NoWebSearch, TavilySearch, WebSearch
from app.core.config import Settings
from app.modules.resolver.search_budget import BudgetedSearch, SearchAllowance, SqlSearchStore

SEARCH_TIMEOUT_SECONDS = 20


def build_search(session: Session, user_id: int, settings: Settings) -> WebSearch:
    if not settings.tavily_api_key:
        return NoWebSearch()
    tavily = TavilySearch(httpx.Client(timeout=SEARCH_TIMEOUT_SECONDS), settings.tavily_api_key)
    allowance = SearchAllowance(settings.search_queries_per_day, settings.search_cache_days)
    return BudgetedSearch(tavily, SqlSearchStore(session, user_id), allowance)


def build_rendered_fetcher(fetcher: PageFetcher, settings: Settings) -> PageFetcher:
    if not settings.resolver_render_pages or not isinstance(fetcher, PoliteFetcher):
        return NoPageFetcher()
    return RenderedPageFetcher(fetcher, ChromiumRenderer(), settings.resolver_render_budget)
