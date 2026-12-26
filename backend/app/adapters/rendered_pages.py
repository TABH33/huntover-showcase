from dataclasses import dataclass
from typing import Protocol

from app.adapters.employer_pages import (
    OK,
    USER_AGENT,
    FetchedPage,
    PoliteFetcher,
    parse_page,
)
from app.core.platform_rules import is_openable

NAVIGATION_TIMEOUT_MS = 25000
BROWSER_ARGUMENTS = ["--no-sandbox", "--disable-dev-shm-usage"]


@dataclass(frozen=True)
class RenderedResponse:
    status: int
    url: str
    html: str


class PageRenderer(Protocol):
    def render(self, url: str) -> RenderedResponse | None: ...


class ChromiumRenderer:
    """Headless Chromium for employer pages that build their job list with JavaScript."""

    def render(self, url: str) -> RenderedResponse | None:
        from playwright.sync_api import Error, sync_playwright  # noqa: PLC0415

        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(args=BROWSER_ARGUMENTS)
                try:
                    page = browser.new_page(user_agent=USER_AGENT)
                    response = page.goto(
                        url, wait_until="networkidle", timeout=NAVIGATION_TIMEOUT_MS
                    )
                    if response is None:
                        return None
                    return RenderedResponse(response.status, page.url, page.content())
                finally:
                    browser.close()
        except Error:
            return None


class RenderedPageFetcher:
    """Same politeness as PoliteFetcher (robots.txt, pace, budget); a refusal is final."""

    def __init__(self, polite: PoliteFetcher, renderer: PageRenderer, budget: int) -> None:
        self._polite = polite
        self._renderer = renderer
        self._budget = budget

    @property
    def exhausted(self) -> bool:
        return self._budget <= 0

    def fetch(self, url: str) -> FetchedPage | None:
        if self._budget <= 0 or not self._polite.permits(url):
            return None
        if not self._polite.reserve_request(url):
            return None
        self._budget -= 1
        rendered = self._renderer.render(url)
        if rendered is None or rendered.status != OK or not is_openable(rendered.url):
            return None
        return parse_page(rendered.url, rendered.html)


class NoPageFetcher:
    exhausted = True

    def fetch(self, url: str) -> FetchedPage | None:
        return None
