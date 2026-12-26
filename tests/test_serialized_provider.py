import threading
import time
from concurrent.futures import ThreadPoolExecutor

from app.adapters.llm_provider import LLMReply, LLMRequest, TokenUsage
from app.adapters.serialized_provider import SerializedProvider
from app.core.ai import ProviderTier


class SlowProvider:
    name = "slow"
    tier = ProviderTier.LOCAL

    def __init__(self) -> None:
        self.running = 0
        self.most_running = 0
        self._lock = threading.Lock()

    def complete(self, request: LLMRequest) -> LLMReply:
        with self._lock:
            self.running += 1
            self.most_running = max(self.most_running, self.running)
        time.sleep(0.02)
        with self._lock:
            self.running -= 1
        return LLMReply(text="ok", usage=TokenUsage(1, 1))


def test_only_one_request_reaches_the_model_at_a_time() -> None:
    slow = SlowProvider()
    provider = SerializedProvider(slow, threading.BoundedSemaphore(1))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: provider.complete(LLMRequest("i", "p")), range(4)))

    assert slow.most_running == 1


def test_it_keeps_the_name_and_tier_of_the_wrapped_provider() -> None:
    provider = SerializedProvider(SlowProvider(), threading.BoundedSemaphore(1))

    assert (provider.name, provider.tier) == ("slow", ProviderTier.LOCAL)
