from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.adapters.employer_pages import PoliteFetcher
from app.adapters.rendered_pages import RenderedPageFetcher
from app.adapters.web_search import SearchHit
from app.core.errors import WebSearchError
from app.modules.resolver.search_budget import BudgetedSearch, SearchAllowance
from fakes import FakePageRenderer, FakeWebSearch, InMemorySearchStore

NOON = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
HIT = SearchHit("Acme", "https://acme.example/", "")


def budgeted(inner: FakeWebSearch, cap: int = 2, clock=lambda: NOON) -> BudgetedSearch:
    return BudgetedSearch(inner, InMemorySearchStore(), SearchAllowance(cap, 30, clock))


def test_a_repeated_query_is_served_from_the_cache_without_a_new_search() -> None:
    inner = FakeWebSearch([HIT])
    search = budgeted(inner)

    search.search("Acme  Careers")
    again = search.search("acme careers")

    assert again == [HIT]
    assert inner.queries == ["Acme  Careers"]


def test_new_searches_stop_when_the_daily_allowance_is_used() -> None:
    search = budgeted(FakeWebSearch([HIT]), cap=2)
    search.search("one")
    search.search("two")

    with pytest.raises(WebSearchError, match="allowance"):
        search.search("three")


def test_the_allowance_starts_again_the_next_day() -> None:
    moments = [NOON, NOON, NOON + timedelta(days=1)]
    inner = FakeWebSearch([HIT])
    search = budgeted(inner, cap=1, clock=lambda: moments.pop(0) if len(moments) > 1 else NOON)
    search.search("one")

    assert search.searches_today() == 1


def polite() -> PoliteFetcher:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /private\n")
        return httpx.Response(200, text="<html></html>")

    client = httpx.Client(transport=httpx.MockTransport(answer))
    return PoliteFetcher(client, 20)


def test_a_rendered_page_is_read_when_robots_allow_it() -> None:
    renderer = FakePageRenderer({"https://acme.example/careers": "<html><body>Jobs</body></html>"})
    fetcher = RenderedPageFetcher(polite(), renderer, 5)

    page = fetcher.fetch("https://acme.example/careers")

    assert page is not None and renderer.rendered == ["https://acme.example/careers"]


def test_a_page_disallowed_by_robots_is_never_opened_in_the_browser() -> None:
    renderer = FakePageRenderer({"https://acme.example/private": "<html></html>"})

    assert RenderedPageFetcher(polite(), renderer, 5).fetch("https://acme.example/private") is None
    assert renderer.rendered == []


def test_a_refused_page_is_final_and_seek_is_never_rendered() -> None:
    renderer = FakePageRenderer({"https://acme.example/jobs": "<html></html>"}, status=403)
    fetcher = RenderedPageFetcher(polite(), renderer, 5)

    assert fetcher.fetch("https://acme.example/jobs") is None
    assert fetcher.fetch("https://www.seek.com.au/job/1") is None


def test_the_rendering_budget_is_respected() -> None:
    renderer = FakePageRenderer({"https://acme.example/a": "<html><body>x</body></html>"})
    fetcher = RenderedPageFetcher(polite(), renderer, 1)

    fetcher.fetch("https://acme.example/a")

    assert fetcher.exhausted
    assert fetcher.fetch("https://acme.example/a") is None
