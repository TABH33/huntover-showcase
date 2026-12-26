from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.errors import WebSearchError

TAVILY_URL = "https://api.tavily.com/search"
TAVILY_USAGE_URL = "https://api.tavily.com/usage"
RESULTS_WANTED = 5
OK = 200


@dataclass(frozen=True)
class SearchHit:
    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class SearchCredits:
    used: int
    limit: int


class WebSearch(Protocol):
    def search(self, query: str) -> list[SearchHit]: ...


class NoWebSearch:
    def search(self, query: str) -> list[SearchHit]:
        return []


class TavilySearch:
    """Tavily search API (free tier, no card): used only to find a company's official website."""

    def __init__(self, client: httpx.Client, api_key: str) -> None:
        self._client = client
        self._api_key = api_key

    def search(self, query: str) -> list[SearchHit]:
        try:
            response = self._client.post(
                TAVILY_URL,
                headers={"Authorization": f"Bearer {self._api_key}"},
                json={"query": query, "max_results": RESULTS_WANTED, "search_depth": "basic"},
            )
        except httpx.HTTPError as error:
            raise WebSearchError(f"Tavily could not be reached: {error}") from error
        if response.status_code != OK:
            raise WebSearchError(f"Tavily answered {response.status_code}.")
        return self._read_hits(response)

    def credits(self) -> SearchCredits:
        try:
            response = self._client.get(
                TAVILY_USAGE_URL, headers={"Authorization": f"Bearer {self._api_key}"}
            )
            account = response.json()["account"]
            return SearchCredits(int(account["plan_usage"]), int(account["plan_limit"]))
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as error:
            raise WebSearchError(f"Tavily usage could not be read: {error}") from error

    @staticmethod
    def _read_hits(response: httpx.Response) -> list[SearchHit]:
        return [
            SearchHit(item.get("title", ""), item.get("url", ""), item.get("content", ""))
            for item in response.json().get("results", [])
        ]
