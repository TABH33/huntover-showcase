from dataclasses import dataclass
from typing import Protocol

from app.core.ai import ProviderTier, ReplyFormat


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int = 0

    @property
    def total(self) -> int:
        """Fresh input plus output: what spend caps count. Cache reads are only logged."""
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class LLMRequest:
    instructions: str
    prompt: str
    reply_format: ReplyFormat = ReplyFormat.TEXT
    context_tokens: int = 0


@dataclass(frozen=True)
class LLMReply:
    text: str
    usage: TokenUsage


class LLMProvider(Protocol):
    name: str
    tier: ProviderTier

    def complete(self, request: LLMRequest) -> LLMReply: ...
