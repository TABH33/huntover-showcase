import re

import httpx

from app.adapters.llm_provider import LLMReply, LLMRequest, TokenUsage
from app.core.ai import ProviderTier, ReplyFormat
from app.core.errors import AiReplyError, AiUnavailableError

REQUEST_TIMEOUT_SECONDS = 300
MAXIMUM_REPLY_TOKENS = 1200
# Qwen3 reasons at length unless told not to; on a CPU that costs minutes per answer.
NO_THINKING_SWITCH = "\n\n/no_think"
THINKING_BLOCK = re.compile(r"^.*?</think>|<think>.*?</think>", re.DOTALL)


class OllamaProvider:
    name = "ollama"
    tier = ProviderTier.LOCAL

    def __init__(self, client: httpx.Client, model: str) -> None:
        self._client = client
        self._model = model

    def complete(self, request: LLMRequest) -> LLMReply:
        body = self._chat(self._build_payload(request))
        try:
            text = body["message"]["content"]
            usage = TokenUsage(body.get("prompt_eval_count", 0), body.get("eval_count", 0))
        except (KeyError, TypeError) as error:
            raise AiReplyError("The local model sent an unexpected response.") from error
        return LLMReply(text=THINKING_BLOCK.sub("", text).strip(), usage=usage)

    def _build_payload(self, request: LLMRequest) -> dict:
        payload = {
            "model": self._model,
            "stream": False,
            "think": False,
            "options": {"num_predict": MAXIMUM_REPLY_TOKENS},
            "messages": [
                {"role": "system", "content": request.instructions},
                {"role": "user", "content": request.prompt + NO_THINKING_SWITCH},
            ],
        }
        if request.context_tokens:
            payload["options"]["num_ctx"] = request.context_tokens
        if request.reply_format == ReplyFormat.JSON:
            payload["format"] = "json"
        return payload

    def _chat(self, payload: dict) -> dict:
        try:
            response = self._client.post("/api/chat", json=payload)
        except httpx.TimeoutException as error:
            raise AiUnavailableError(
                f"the local model did not answer within {REQUEST_TIMEOUT_SECONDS} seconds"
            ) from error
        except httpx.TransportError as error:
            raise AiUnavailableError(
                f"the local model server is not reachable at {self._client.base_url}. "
                "Start Ollama or set OLLAMA_BASE_URL"
            ) from error
        if response.status_code == httpx.codes.NOT_FOUND:
            raise AiUnavailableError(
                f"the local model {self._model} is not installed. Run: ollama pull {self._model}"
            )
        try:
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPStatusError, ValueError) as error:
            raise AiReplyError("The local model server returned an error.") from error


def build_ollama_provider(base_url: str, model: str) -> OllamaProvider:
    client = httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS)
    return OllamaProvider(client, model)
