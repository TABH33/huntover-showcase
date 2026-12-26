import json

import httpx

from app.adapters.fallback_provider import FallbackProvider
from app.adapters.llm_provider import LLMReply, LLMRequest, TokenUsage
from app.adapters.ollama_provider import OllamaProvider
from app.core.ad_excerpt import excerpt_for_scoring
from app.core.ai import ProviderTier
from app.core.errors import AiReplyError, AiUnavailableError


class ScriptedProvider:
    tier = ProviderTier.LOCAL

    def __init__(self, name: str, outcome: Exception | str) -> None:
        self.name = name
        self._outcome = outcome
        self.calls = 0

    def complete(self, request: LLMRequest) -> LLMReply:
        self.calls += 1
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return LLMReply(self._outcome, TokenUsage(1, 1))


def test_a_timeout_on_the_main_model_is_retried_once_on_the_smaller_one() -> None:
    main = ScriptedProvider("big", AiUnavailableError("timed out"))
    small = ScriptedProvider("small", "answer")

    reply = FallbackProvider(main, small).complete(LLMRequest("i", "p"))

    assert reply.text == "answer" and (main.calls, small.calls) == (1, 1)


def test_a_server_error_such_as_out_of_memory_also_falls_back() -> None:
    main = ScriptedProvider("big", AiReplyError("The local model server returned an error."))

    assert FallbackProvider(main, ScriptedProvider("small", "ok")).complete(LLMRequest("i", "p"))


def test_when_the_smaller_model_fails_too_the_error_is_raised_not_looped() -> None:
    main = ScriptedProvider("big", AiUnavailableError("down"))
    small = ScriptedProvider("small", AiUnavailableError("also down"))

    try:
        FallbackProvider(main, small).complete(LLMRequest("i", "p"))
    except AiUnavailableError as error:
        assert "also down" in str(error)
    assert (main.calls, small.calls) == (1, 1)


def test_a_healthy_main_model_is_the_only_one_used() -> None:
    main, small = ScriptedProvider("big", "fine"), ScriptedProvider("small", "x")

    FallbackProvider(main, small).complete(LLMRequest("i", "p"))

    assert small.calls == 0


def test_the_context_size_is_sent_to_ollama_only_when_asked() -> None:
    seen: list[dict] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "hi"}})

    client = httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(answer))
    provider = OllamaProvider(client, "m")

    provider.complete(LLMRequest("i", "p", context_tokens=4096))
    provider.complete(LLMRequest("i", "p"))

    assert seen[0]["options"]["num_ctx"] == 4096 and "num_ctx" not in seen[1]["options"]


LONG_AD = (
    "Title: Backend Engineer\nCompany: Acme\nDescription: "
    + "We are a friendly company. " * 20
    + "\n\nBenefits\n\n"
    + "Free lunch and a gym. " * 300
    + "\n\nWhat you will do\n\n"
    + "Build and run services in Python. " * 20
    + "\n\nRequirements\n\n"
    + "Two years with FastAPI and SQL. " * 20
)


def test_the_excerpt_keeps_the_header_and_the_duties_and_drops_the_benefits() -> None:
    excerpt = excerpt_for_scoring(LONG_AD)

    assert excerpt.startswith("Title: Backend Engineer\nCompany: Acme")
    assert "Build and run services" in excerpt and "FastAPI and SQL" in excerpt
    assert "Free lunch" not in excerpt


def test_an_ad_without_headings_is_cut_to_its_first_words() -> None:
    ad = "Title: Dev\nCompany: A\nDescription: " + " ".join(f"w{n}" for n in range(3000))

    words = excerpt_for_scoring(ad, max_words=100).split()

    assert "w0" in words and "w2999" not in words and len(words) < 110


def test_a_short_ad_is_left_whole() -> None:
    ad = "Title: Dev\nCompany: A\nDescription: Short ad about building things."

    assert "Short ad about building things." in excerpt_for_scoring(ad)
