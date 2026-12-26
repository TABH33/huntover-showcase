from app.adapters.llm_provider import LLMProvider, LLMReply, LLMRequest
from app.core.errors import AiReplyError, AiUnavailableError


class FallbackProvider:
    """One retry on a smaller model when the main one times out, is out of memory or is down."""

    def __init__(self, primary: LLMProvider, fallback: LLMProvider) -> None:
        self._primary = primary
        self._fallback = fallback
        self.name = primary.name
        self.tier = primary.tier

    def complete(self, request: LLMRequest) -> LLMReply:
        try:
            return self._primary.complete(request)
        except (AiUnavailableError, AiReplyError):
            return self._fallback.complete(request)
