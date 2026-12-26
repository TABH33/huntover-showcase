import httpx
import pytest

from app.adapters.web_search import TavilySearch
from app.core.errors import WebSearchError


def client_answering(status: int, body: dict) -> tuple[httpx.Client, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(respond)), seen


def test_results_are_read_and_the_key_is_sent_as_a_bearer_token() -> None:
    client, seen = client_answering(
        200, {"results": [{"title": "Acme", "url": "https://acme.example/", "content": "About"}]}
    )

    hits = TavilySearch(client, "tvly-test").search("Acme official website")

    assert [(hit.title, hit.url) for hit in hits] == [("Acme", "https://acme.example/")]
    assert seen[0].headers["Authorization"] == "Bearer tvly-test"


def test_a_refused_request_is_a_domain_error() -> None:
    client, _ = client_answering(432, {})

    with pytest.raises(WebSearchError, match="432"):
        TavilySearch(client, "tvly-test").search("Acme")
