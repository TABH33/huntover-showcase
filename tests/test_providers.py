import json
from datetime import UTC, datetime

import anthropic
import httpx
import pytest
from cryptography.fernet import Fernet

from app.adapters.claude_provider import ClaudeProvider, find_retry_time
from app.adapters.llm_provider import LLMRequest
from app.adapters.ollama_provider import OllamaProvider
from app.adapters.secret_cipher import FernetCipher
from app.core.ai import ReplyFormat
from app.core.errors import AiReplyError, AiUnavailableError, SecretError, UsageLimitReachedError

REQUEST = LLMRequest("Be brief.", "Say hi.")


def build_ollama(handler) -> OllamaProvider:
    client = httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler))
    return OllamaProvider(client, "small-model")


def test_ollama_reply_text_and_token_counts_are_read() -> None:
    body = {"message": {"content": "hi"}, "prompt_eval_count": 12, "eval_count": 3}
    provider = build_ollama(lambda request: httpx.Response(200, json=body))

    reply = provider.complete(REQUEST)

    assert (reply.text, reply.usage.input_tokens, reply.usage.output_tokens) == ("hi", 12, 3)


def test_ollama_thinking_blocks_are_removed() -> None:
    body = {"message": {"content": "<think>hmm</think>\nanswer"}}
    provider = build_ollama(lambda request: httpx.Response(200, json=body))

    assert provider.complete(REQUEST).text == "answer"


def test_unreachable_ollama_is_reported_as_unavailable() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    with pytest.raises(AiUnavailableError, match="OLLAMA_BASE_URL"):
        build_ollama(refuse).complete(REQUEST)


def test_missing_model_tells_the_user_how_to_pull_it() -> None:
    provider = build_ollama(lambda request: httpx.Response(404, json={"error": "not found"}))

    with pytest.raises(AiUnavailableError, match="ollama pull small-model"):
        provider.complete(REQUEST)


def test_malformed_ollama_reply_is_rejected() -> None:
    provider = build_ollama(lambda request: httpx.Response(200, json={"unexpected": 1}))

    with pytest.raises(AiReplyError):
        provider.complete(REQUEST)


class RaisingMessages:
    def __init__(self, error: Exception) -> None:
        self._error = error

    def create(self, **_: object) -> None:
        raise self._error


class StubAnthropic:
    def __init__(self, error: Exception) -> None:
        self.messages = RaisingMessages(error)


def build_response(status: int, headers: dict[str, str]) -> httpx.Response:
    request = httpx.Request("POST", "https://api.example.test/v1/messages")
    return httpx.Response(status, headers=headers, request=request)


def test_claude_rate_limit_becomes_a_usage_limit_with_the_retry_time() -> None:
    response = build_response(429, {"retry-after": "60"})
    error = anthropic.RateLimitError("slow down", response=response, body=None)
    provider = ClaudeProvider(StubAnthropic(error), "model")

    with pytest.raises(UsageLimitReachedError) as raised:
        provider.complete(REQUEST)

    assert raised.value.retry_after is not None
    assert raised.value.retry_after > datetime.now(UTC)


def test_retry_time_is_unknown_without_a_header() -> None:
    assert find_retry_time(build_response(429, {})) is None


def test_rejected_claude_credentials_are_reported_as_unavailable() -> None:
    response = build_response(401, {})
    error = anthropic.AuthenticationError("bad key", response=response, body=None)

    with pytest.raises(AiUnavailableError):
        ClaudeProvider(StubAnthropic(error), "model").complete(REQUEST)


def test_cipher_round_trips_a_secret_without_storing_it_in_clear() -> None:
    cipher = FernetCipher(Fernet.generate_key().decode())

    stored = cipher.encrypt("token-123")

    assert "token-123" not in stored
    assert cipher.decrypt(stored) == "token-123"


def test_cipher_rejects_a_missing_key() -> None:
    with pytest.raises(SecretError):
        FernetCipher("")


def test_cipher_rejects_a_secret_from_another_key() -> None:
    stored = FernetCipher(Fernet.generate_key().decode()).encrypt("token-123")

    with pytest.raises(SecretError):
        FernetCipher(Fernet.generate_key().decode()).decrypt(stored)


def test_ollama_asks_for_json_and_no_reasoning_when_a_structured_reply_is_wanted() -> None:
    sent: list[dict] = []

    def capture(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "{}"}})

    build_ollama(capture).complete(LLMRequest("Be brief.", "Say hi.", ReplyFormat.JSON))

    assert sent[0]["format"] == "json"
    assert sent[0]["messages"][1]["content"].endswith("/no_think")
    assert sent[0]["options"]["num_predict"] > 0


def test_slow_ollama_is_reported_as_a_timeout_not_as_unreachable() -> None:
    def time_out(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    with pytest.raises(AiUnavailableError, match="did not answer"):
        build_ollama(time_out).complete(REQUEST)
