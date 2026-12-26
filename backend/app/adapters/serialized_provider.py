import threading

from app.adapters.llm_provider import LLMProvider, LLMReply, LLMRequest


class SerializedProvider:
    """Lets a limited number of requests reach the model at once; a CPU runs one at a time."""

    def __init__(self, inner: LLMProvider, turnstile: threading.BoundedSemaphore) -> None:
        self._inner = inner
        self._turnstile = turnstile
        self.name = inner.name
        self.tier = inner.tier

    def complete(self, request: LLMRequest) -> LLMReply:
        with self._turnstile:
            return self._inner.complete(request)
