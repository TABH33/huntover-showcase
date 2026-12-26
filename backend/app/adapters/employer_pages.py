import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Protocol
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
import trafilatura

from app.core.platform_rules import is_openable

USER_AGENT = "HuntOver/0.3 (personal job-search assistant; polite, robots.txt respected)"
SECONDS_BETWEEN_REQUESTS = 1.0
DEFAULT_REQUEST_BUDGET = 150
TEXT_LIMIT = 20000
OK = 200


@dataclass(frozen=True)
class PageLink:
    address: str
    label: str


@dataclass(frozen=True)
class FetchedPage:
    url: str
    html: str
    text: str
    links: tuple[PageLink, ...]


@dataclass(frozen=True)
class FetchTiming:
    pause: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


class PageFetcher(Protocol):
    def fetch(self, url: str) -> FetchedPage | None:
        """The page, or None when robots.txt, platform rules, budget or the server refuse."""
        ...


class LinkCollector(HTMLParser):
    def __init__(self, base: str) -> None:
        super().__init__()
        self._base = base
        self._open: list[str] = []
        self._labels: list[list[str]] = []
        self.links: list[PageLink] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._open.append(dict(attrs).get("href") or "")
            self._labels.append([])

    def handle_data(self, data: str) -> None:
        if self._labels:
            self._labels[-1].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._open:
            href = self._open.pop()
            label = " ".join("".join(self._labels.pop()).split())
            if href:
                self.links.append(PageLink(urldefrag(urljoin(self._base, href))[0], label))


def parse_page(url: str, html: str) -> FetchedPage:
    collector = LinkCollector(url)
    collector.feed(html)
    text = (trafilatura.extract(html, include_links=False) or "")[:TEXT_LIMIT]
    return FetchedPage(url=url, html=html, text=text, links=tuple(collector.links))


class PoliteFetcher:
    """One request a second per site, robots.txt first, a clear User-Agent, a request budget."""

    def __init__(
        self,
        client: httpx.Client,
        budget: int = DEFAULT_REQUEST_BUDGET,
        timing: FetchTiming | None = None,
    ) -> None:
        timing = timing or FetchTiming()
        self._client = client
        self._budget = budget
        self._pause = timing.pause
        self._clock = timing.clock
        self._last_request: dict[str, float] = {}
        self._rules: dict[str, RobotFileParser | None] = {}
        self._cache: dict[str, FetchedPage | None] = {}

    @property
    def exhausted(self) -> bool:
        return self._budget <= 0

    def fetch(self, url: str) -> FetchedPage | None:
        if url in self._cache:
            return self._cache[url]
        page = self._fetch_allowed(url)
        self._cache[url] = page
        return page

    def permits(self, url: str) -> bool:
        return is_openable(url) and self._is_allowed(url)

    def reserve_request(self, url: str) -> bool:
        """Spends one request from the budget and waits for this site's turn."""
        if self._budget <= 0:
            return False
        self._budget -= 1
        self._wait_for_turn(urlparse(url).netloc)
        return True

    def _fetch_allowed(self, url: str) -> FetchedPage | None:
        if not is_openable(url) or not self._is_allowed(url):
            return None
        response = self._get(url)
        if response is None or response.status_code != OK or not is_openable(str(response.url)):
            return None
        return parse_page(str(response.url), response.text)

    def _is_allowed(self, url: str) -> bool:
        parts = urlparse(url)
        host = parts.netloc
        if host not in self._rules:
            self._rules[host] = self._read_rules(parts.scheme, host)
        rules = self._rules[host]
        return rules is not None and rules.can_fetch(USER_AGENT, url)

    def _read_rules(self, scheme: str, host: str) -> RobotFileParser | None:
        response = self._get(f"{scheme}://{host}/robots.txt")
        if response is None:
            return None
        rules = RobotFileParser()
        if response.status_code == OK:
            rules.parse(response.text.splitlines())
        else:
            rules.parse([])
        return rules

    def _get(self, url: str) -> httpx.Response | None:
        if self._budget <= 0:
            return None
        self._budget -= 1
        self._wait_for_turn(urlparse(url).netloc)
        try:
            return self._client.get(url, headers={"User-Agent": USER_AGENT}, follow_redirects=True)
        except httpx.HTTPError:
            return None

    def _wait_for_turn(self, host: str) -> None:
        elapsed = self._clock() - self._last_request.get(host, float("-inf"))
        if elapsed < SECONDS_BETWEEN_REQUESTS:
            self._pause(SECONDS_BETWEEN_REQUESTS - elapsed)
        self._last_request[host] = self._clock()
